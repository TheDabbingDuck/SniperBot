import os
import re
import csv
import time
import argparse
from datetime import datetime
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
from dotenv import load_dotenv

load_dotenv()

# --- CONFIGURATION ---
SLACK_BOT_TOKEN = os.environ.get("SLACK_BOT_TOKEN")
CHANNEL_ID = os.environ.get("CHANNEL_ID")

if not SLACK_BOT_TOKEN or not CHANNEL_ID:
    print("Error: SLACK_BOT_TOKEN and CHANNEL_ID must be set in your .env file.")
    exit(1)

client = WebClient(token=SLACK_BOT_TOKEN)
user_cache = {}

def get_workspace_url():
    """Fetches the base URL for the Slack workspace to construct message links."""
    print("Fetching workspace info...")
    try:
        response = client.team_info()
        return response["team"]["url"]
    except SlackApiError as e:
        print(f"Warning: Could not fetch workspace URL - {e.response['error']}")
        return "https://app.slack.com/"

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

    if mimetype == "image/gif":
        return False

    return mimetype.startswith("image/") or mimetype.startswith("video/")

def fetch_thread_mentions(msg_ts, user_id):
    """Fetches thread replies for a message and returns @mentions from the same user."""
    try:
        response = client.conversations_replies(
            channel=CHANNEL_ID,
            ts=msg_ts,
            limit=50
        )
        replies = response.get("messages", [])
        for reply in replies:
            # Skip the parent message itself
            if reply.get("ts") == msg_ts:
                continue
            # Only check replies from the same user
            if reply.get("user") == user_id:
                mentions = re.findall(r'<@(U[A-Z0-9]+)>', reply.get("text", ""))
                if mentions:
                    return mentions
    except SlackApiError as e:
        if e.response.status_code == 429:
            delay = int(e.response.headers.get('Retry-After', 5))
            print(f"Rate limited on thread fetch. Sleeping for {delay} seconds...")
            time.sleep(delay)
            return fetch_thread_mentions(msg_ts, user_id)
        else:
            print(f"Warning: Could not fetch thread for {msg_ts} - {e.response['error']}")
    return None

def process_time_range(start_ts, end_ts, workspace_url):
    """Fetches messages and identifies snipes using a 2-minute time buffer."""
    messages = []
    cursor = None
    while True:
        try:
            kwargs = {
                "channel": CHANNEL_ID,
                "oldest": start_ts,
                "latest": end_ts,
                "limit": 200
            }
            if cursor:
                kwargs["cursor"] = cursor
            response = client.conversations_history(**kwargs)
            messages.extend(response.get("messages", []))

            if response.get("has_more"):
                cursor = response["response_metadata"]["next_cursor"]
            else:
                break
        except SlackApiError as e:
            if e.response.status_code == 429:
                delay = int(e.response.headers.get('Retry-After', 5))
                print(f"Rate limited on history fetch. Sleeping for {delay} seconds...")
                time.sleep(delay)
            else:
                print(f"Error fetching messages: {e.response['error']}")
                return None, None

    # Reverse list so it flows chronologically from oldest to newest
    messages.reverse()

    stats = {}
    consumed_msg_ids = set()
    snipe_msg_ids = set()
    manual_review_ids = set()
    pending_snipes = {}
    manual_review = []

    def record_snipe(sniper_id, target_ids):
        sniper = get_username(sniper_id)
        if sniper not in stats:
            stats[sniper] = {"snipes_done": 0, "times_sniped": 0}
        stats[sniper]["snipes_done"] += len(target_ids)

        for t_id in target_ids:
            target = get_username(t_id)
            if target not in stats:
                stats[target] = {"snipes_done": 0, "times_sniped": 0}
            stats[target]["times_sniped"] += 1

    def push_to_manual_review(msg):
        """Helper to add a message to the manual review list."""
        ts_str = msg.get("ts", "0")
        ts_float = float(ts_str)
        dt_string = datetime.fromtimestamp(ts_float).strftime('%Y-%m-%d %H:%M:%S')
        link_ts = "p" + ts_str.replace(".", "")
        message_link = f"{workspace_url}archives/{CHANNEL_ID}/{link_ts}"
        files = msg.get("files", [])
        manual_review.append({
            "timestamp": dt_string,
            "sender": get_username(msg.get("user")),
            "text": msg.get("text", ""),
            "has_files": len(files) > 0,
            "link": message_link
        })

    ALLOWED_SUBTYPES = {None, "file_share", "thread_broadcast"}

    # Phase 1: Identify all complete and multi-message snipes
    for msg in messages:
        if msg.get("bot_id") or msg.get("subtype") not in ALLOWED_SUBTYPES:
            continue

        user_id = msg.get("user")
        msg_id = msg.get("ts")
        ts_float = float(msg_id)

        text = msg.get("text", "")
        files = msg.get("files", [])

        has_media = any(is_valid_snipe_file(f) for f in files)
        mentions = re.findall(r'<@(U[A-Z0-9]+)>', text)

        # 1. Complete Snipe in one message
        if has_media and mentions:
            record_snipe(user_id, mentions)
            consumed_msg_ids.add(msg_id)
            snipe_msg_ids.add(msg_id)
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
                        snipe_msg_ids.add(msg_id)
                        snipe_msg_ids.add(pending["msg_id"])
                        del pending_snipes[user_id]
                        continue

                # About to overwrite a pending entry — push old one to manual review
                push_to_manual_review(pending["original_msg"])
                consumed_msg_ids.add(pending["msg_id"])
                manual_review_ids.add(pending["msg_id"])

            # Log new pending state
            pending_snipes[user_id] = {
                "ts": ts_float,
                "type": "media" if has_media else "ping",
                "mentions": mentions,
                "msg_id": msg_id,
                "original_msg": msg
            }

    # Phase 1.5: Check thread replies for unmatched media-only messages
    unmatched_media = [
        (uid, p) for uid, p in pending_snipes.items() if p["type"] == "media"
    ]
    if unmatched_media:
        print(f"Checking thread replies for {len(unmatched_media)} unmatched media message(s)...")
    for user_id, pending in unmatched_media:
        thread_mentions = fetch_thread_mentions(pending["msg_id"], user_id)
        if thread_mentions:
            record_snipe(user_id, thread_mentions)
            consumed_msg_ids.add(pending["msg_id"])
            snipe_msg_ids.add(pending["msg_id"])
            del pending_snipes[user_id]

    # Push any remaining pending snipes to manual review
    for user_id, pending in pending_snipes.items():
        push_to_manual_review(pending["original_msg"])
        consumed_msg_ids.add(pending["msg_id"])
        manual_review_ids.add(pending["msg_id"])

    # Phase 2: Build Manual Review pile (Filtered for Noise)
    for msg in messages:
        if msg.get("bot_id") or msg.get("subtype") not in ALLOWED_SUBTYPES:
            continue

        ts_str = msg.get("ts", "0")
        if ts_str not in consumed_msg_ids:
            text = msg.get("text", "")
            files = msg.get("files", [])
            has_media = any(is_valid_snipe_file(f) for f in files)
            mentions = re.findall(r'<@(U[A-Z0-9]+)>', text)

            # If the message has neither valid media nor a ping, skip it entirely.
            if not has_media and not mentions:
                continue

            push_to_manual_review(msg)
            manual_review_ids.add(ts_str)

    # Reconciliation summary — classify each message into exactly one bucket
    total = len(messages)
    count_skipped = 0
    count_snipe = 0
    count_manual = 0
    count_noise = 0
    for m in messages:
        if m.get("bot_id") or m.get("subtype") not in ALLOWED_SUBTYPES:
            count_skipped += 1
        elif m.get("ts") in snipe_msg_ids:
            count_snipe += 1
        elif m.get("ts") in manual_review_ids:
            count_manual += 1
        else:
            count_noise += 1
    accounted = count_skipped + count_snipe + count_manual + count_noise

    print(f"\n--- Message Reconciliation ---")
    print(f"Total messages fetched:  {total}")
    print(f"Skipped (bot/subtype):   {count_skipped}")
    print(f"Matched as snipes:       {count_snipe}")
    print(f"Sent to manual review:   {count_manual}")
    print(f"Noise (no media/pings):  {count_noise}")
    print(f"Accounted for:           {accounted}")
    if accounted != total:
        print(f"WARNING: {total - accounted} message(s) unaccounted for!")
    else:
        print(f"All messages accounted for.")
    print(f"------------------------------\n")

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
        timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        stats_f_name = f"stats_{timestamp}.csv"
        review_f_name = f"manual_review_{timestamp}.csv"

        with open(stats_f_name, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["name", "snipes", "sniped"])
            for name, data in sorted(stats_data.items(), key=lambda x: x[1]["snipes_done"], reverse=True):
                writer.writerow([name, data["snipes_done"], data["times_sniped"]])

        with open(review_f_name, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "sender", "text", "has_files", "link"])
            for entry in sorted(review_log, key=lambda x: x["timestamp"]):
                writer.writerow([
                    entry["timestamp"],
                    entry["sender"],
                    entry["text"],
                    entry["has_files"],
                    entry["link"]
                ])

        print(f"Success! Processed {len(stats_data)} users and flagged {len(review_log)} messages for manual review.")
        print(f"Outputs saved to {stats_f_name} and {review_f_name}.")
