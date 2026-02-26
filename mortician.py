# # --- CONFIGURATION ---
# SLACK_BOT_TOKEN = os.environ.get("SLACK_BOT_TOKEN", "xoxb-7293609531153-10579764551747-yrS2Mqzkxlnzm6lkaZwxiJS4")
# CHANNEL_ID = "C07862KQ4MB"

import os
import re
import json
import time
import argparse
from datetime import datetime
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

# --- CONFIGURATION ---
SLACK_BOT_TOKEN = os.environ.get("SLACK_BOT_TOKEN", "xoxb-7293609531153-10579764551747-yrS2Mqzkxlnzm6lkaZwxiJS4")
CHANNEL_ID = "C07862KQ4MB"

client = WebClient(token=SLACK_BOT_TOKEN)
user_cache = {}

def get_workspace_url():
    """Fetches the base URL for the Slack workspace to construct message links."""
    print("Fetching workspace info...")
    try:
        response = client.team_info()
        # Returns format like 'https://myworkspace.slack.com/'
        return response["team"]["url"] 
    except SlackApiError as e:
        print(f"Warning: Could not fetch workspace URL - {e.response['error']}")
        return "https://app.slack.com/" # Fallback

def build_user_cache():
    """Fetches all workspace users at once to avoid users.info rate limits."""
    print("Building workspace user cache...")
    try:
        response = client.users_list()
        for member in response.get("members", []):
            user_cache[member["id"]] = member.get("real_name") or member.get("name")
            
        while response.get("response_metadata", {}).get("next_cursor"):
            cursor = response["response_metadata"]["next_cursor"]
            response = client.users_list(cursor=cursor)
            for member in response.get("members", []):
                user_cache[member["id"]] = member.get("real_name") or member.get("name")
        print(f"Successfully cached {len(user_cache)} users.")
    except SlackApiError as e:
        print(f"Error fetching users list: {e.response['error']}. Will fallback to individual fetching.")

def get_username(user_id):
    """Resolves a Slack User ID to a name, handling rate limits."""
    if not user_id:
        return "Unknown User"
    
    if user_id in user_cache:
        return user_cache[user_id]
        
    while True:
        try:
            response = client.users_info(user=user_id)
            name = response["user"].get("real_name") or response["user"].get("name")
            user_cache[user_id] = name
            return name
        except SlackApiError as e:
            if e.response.status_code == 429:
                delay = int(e.response.headers.get('Retry-After', 5))
                print(f"Rate limited on user fetch. Sleeping for {delay} seconds...")
                time.sleep(delay)
            else:
                print(f"Warning: Could not fetch user {user_id} - {e.response['error']}")
                user_cache[user_id] = user_id
                return user_id

def is_valid_snipe_file(file_obj):
    """Checks if a Slack file is an image or video, strictly excluding GIFs."""
    mimetype = file_obj.get("mimetype", "")
    
    # Explicitly reject GIFs
    if mimetype == "image/gif":
        return False
        
    # Accept any other image or video format
    return mimetype.startswith("image/") or mimetype.startswith("video/")

def process_time_range(start_ts, end_ts, workspace_url):
    """Fetches messages and identifies snipes using a 2-minute time buffer."""
    messages = []
    try:
        response = client.conversations_history(
            channel=CHANNEL_ID,
            oldest=start_ts,
            latest=end_ts,
            limit=200
        )
        messages.extend(response.get("messages", []))
        
        while response.get("has_more"):
            response = client.conversations_history(
                channel=CHANNEL_ID,
                oldest=start_ts,
                latest=end_ts,
                cursor=response["response_metadata"]["next_cursor"],
                limit=200
            )
            messages.extend(response.get("messages", []))
    except SlackApiError as e:
        print(f"Error fetching messages: {e.response['error']}")
        return None, None

    # Reverse list so it flows chronologically from oldest to newest
    messages.reverse()

    stats = {}
    consumed_msg_ids = set() 
    pending_snipes = {}

    def record_snipe(sniper_id, target_ids):
        sniper = get_username(sniper_id)
        if sniper not in stats:
            stats[sniper] = {"snipes_done": 0, "times_sniped": 0}
        stats[sniper]["snipes_done"] += 1
        
        for t_id in target_ids:
            target = get_username(t_id)
            if target not in stats:
                stats[target] = {"snipes_done": 0, "times_sniped": 0}
            stats[target]["times_sniped"] += 1

    # Phase 1: Identify all complete and multi-message snipes
    for msg in messages:
        if msg.get("bot_id") or msg.get("subtype"):
            continue

        user_id = msg.get("user")
        msg_id = msg.get("ts")
        ts_float = float(msg_id)
        
        text = msg.get("text", "")
        files = msg.get("files", [])
        
        # --- UPDATED: Check for valid images/videos instead of just images ---
        has_media = any(is_valid_snipe_file(f) for f in files)
        mentions = re.findall(r'<@(U[A-Z0-9]+)>', text)

        # 1. Complete Snipe in one message
        if has_media and mentions:
            record_snipe(user_id, mentions)
            consumed_msg_ids.add(msg_id)
            pending_snipes.pop(user_id, None) 
            continue

        # 2. Partial Snipe (Media only OR Ping only)
        if has_media or mentions:
            if user_id in pending_snipes:
                pending = pending_snipes[user_id]
                time_diff = ts_float - pending["ts"]
                
                # Check if within 120 seconds (2 minutes)
                if time_diff <= 120:
                    if (has_media and pending["type"] == "ping") or (mentions and pending["type"] == "media"):
                        combined_mentions = mentions if mentions else pending["mentions"]
                        record_snipe(user_id, combined_mentions)
                        
                        consumed_msg_ids.add(msg_id)
                        consumed_msg_ids.add(pending["msg_id"])
                        del pending_snipes[user_id]
                        continue 
            
            # Log new pending state
            pending_snipes[user_id] = {
                "ts": ts_float,
                "type": "media" if has_media else "ping",
                "mentions": mentions,
                "msg_id": msg_id
            }

    # Phase 2: Build Manual Review pile (Filtered for Noise)
    manual_review = []
    for msg in messages:
        if msg.get("bot_id") or msg.get("subtype"):
            continue
            
        ts_str = msg.get("ts", "0")
        if ts_str not in consumed_msg_ids:
            text = msg.get("text", "")
            files = msg.get("files", [])
            has_media = any(is_valid_snipe_file(f) for f in files)
            mentions = re.findall(r'<@(U[A-Z0-9]+)>', text)
            
            # --- NOISE FILTER ---
            # If the message has neither valid media nor a ping, skip it entirely.
            if not has_media and not mentions:
                continue
            
            ts_float = float(ts_str)
            dt_string = datetime.fromtimestamp(ts_float).strftime('%Y-%m-%d %H:%M:%S')
            
            # Construct the direct link to the message
            link_ts = "p" + ts_str.replace(".", "")
            message_link = f"{workspace_url}archives/{CHANNEL_ID}/{link_ts}"
            
            manual_review.append({
                "timestamp": dt_string,
                "sender": get_username(msg.get("user")),
                "text": text,
                "has_files": len(files) > 0,
                "link": message_link
            })

    return stats, manual_review

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Parse Slack Snipes.")
    parser.add_argument("--start", required=True, help="Start time (YYYY-MM-DD HH:MM)")
    parser.add_argument("--end", required=True, help="End time (YYYY-MM-DD HH:MM)")
    args = parser.parse_args()

    try:
        start_dt = datetime.strptime(args.start, "%Y-%m-%d %H:%M")
        end_dt = datetime.strptime(args.end, "%Y-%m-%d %H:%M")
        start_ts = start_dt.timestamp()
        end_ts = end_dt.timestamp()
    except ValueError:
        print("Error: Dates must be in 'YYYY-MM-DD HH:MM' format.")
        exit(1)

    build_user_cache()
    workspace_url = get_workspace_url()
    
    print(f"Fetching data from {args.start} to {args.end}...")
    stats_data, review_log = process_time_range(start_ts, end_ts, workspace_url)

    if stats_data is not None:
        final_output = {
            "metadata": {
                "analysis_run_time": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                "date_range_analyzed": f"{args.start} to {args.end}"
            },
            "stats": stats_data
        }
        stats_f_name = ("stats_" + datetime.now().strftime('%Y-%m-%d_%H-%M-%S') + ".json")
        review_f_name = ("manual_review_" + datetime.now().strftime('%Y-%m-%d_%H-%M-%S') + ".json")

        with open(stats_f_name, "w") as f:
            json.dump(final_output, f, indent=4)
        
        with open(review_f_name, "w") as f:
            json.dump(review_log, f, indent=4)
            
        print(f"Success! Processed {len(stats_data)} users and flagged {len(review_log)} messages for manual review.")
        print("Outputs saved to " + stats_f_name + " and " + review_f_name + ".")