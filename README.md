# Slack Snipe Bot Setup and Usage Guide

This script scans a specified Slack channel over a defined time period, pairs uploaded media (photos/videos) with user mentions, and outputs the statistics to CSV files. It also generates a manual review log for messages that require human verification.

## 1. Install Python

1. Go to [python.org/downloads](https://www.python.org/downloads/) and click the big yellow **"Download Python"** button.
2. Run the installer.
3. **IMPORTANT:** On the very first screen of the installer, check the box at the bottom that says **"Add Python to PATH"**, then click "Install Now".

To verify it installed correctly, open Command Prompt (search "cmd" in the Start menu) and paste:
```
python --version
```
You should see something like `Python 3.12.x`. If you get an error, restart your computer and try again.

## 2. Download the Script

Download or clone this project to a folder on your computer. For example, you might put it in `C:\Users\YourName\Desktop\SniperBot`.

Open Command Prompt and navigate to that folder by pasting:
```
cd C:\Users\YourName\Desktop\SniperBot
```
Replace `C:\Users\YourName\Desktop\SniperBot` with the actual path to wherever you saved the folder. You will need to be in this folder for all of the following steps.

## 3. Create a Virtual Environment

This keeps the script's dependencies separate from the rest of your system. Paste these commands one at a time:
```
python -m venv venv
```
```
venv\Scripts\activate
```
After running the second command, you should see `(venv)` appear at the beginning of your command line. This means the virtual environment is active. **You need to run `venv\Scripts\activate` every time you open a new Command Prompt window before running the script.**

## 4. Install Dependencies

With the virtual environment active (you should see `(venv)` in your prompt), paste:
```
pip install slack_sdk python-dotenv
```
You only need to do this once.

## 5. Configure Credentials

The script needs a Slack bot token and channel ID to work. These are stored in a file called `.env` that you need to create.

1. In the SniperBot folder, find the file called `.env.example`.
2. Make a copy of it and rename the copy to `.env` (remove the `.example` part).
   You can do this from Command Prompt by pasting:
   ```
   copy .env.example .env
   ```
3. Open the `.env` file in Notepad (right-click > Open with > Notepad) and replace the placeholder values with your real Slack bot token and channel ID:
   ```
   SLACK_BOT_TOKEN=xoxb-your-actual-token-here
   CHANNEL_ID=C0YOUR0CHANNEL0ID
   ```
4. Save and close the file.

**Do not share your `.env` file with anyone.** It contains your private Slack credentials.

## 6. Run the Script

Make sure you are in the SniperBot folder and your virtual environment is active (`(venv)` in your prompt), then paste:
```
python mortician.py --start "2026-02-25 23:00" --end "2026-02-25 23:15"
```
Replace the dates and times with the time range you want to analyze. The format is `YYYY-MM-DD HH:MM` (year-month-day hour:minute, 24-hour time).

The script will print progress as it runs and tell you when it's done.

## 7. Output

When the script finishes, it creates two CSV files in the same folder:

* **stats_YYYY-MM-DD_HH-MM-SS.csv** - A leaderboard sorted by most snipes. Columns:
    * `name`: The user's name.
    * `snipes`: Number of successful snipes they completed.
    * `sniped`: Number of times they were sniped.

* **manual_review_YYYY-MM-DD_HH-MM-SS.csv** - Messages that need human verification, sorted oldest to newest. Columns:
    * `timestamp`: When the message was sent.
    * `sender`: Who sent it.
    * `text`: The message text.
    * `has_files`: Whether the message had file attachments.
    * `link`: A direct link to view the message in Slack.

You can open these files in Excel by double-clicking them.

A reconciliation summary is also printed in the terminal showing how many messages were fetched, matched, sent to manual review, or filtered as noise. If all messages are accounted for, you'll see "All messages accounted for."

## 8. Troubleshooting

* **`python` is not recognized**: Python wasn't added to your PATH. Reinstall Python and make sure to check the "Add Python to PATH" box.
* **`ModuleNotFoundError: No module named 'slack_sdk'`**: Your virtual environment isn't active or dependencies aren't installed. Run `venv\Scripts\activate` then `pip install slack_sdk python-dotenv`.
* **Error about missing `SLACK_BOT_TOKEN` or `CHANNEL_ID`**: You haven't created the `.env` file, or the values are empty. See step 5 above.
* **Rate Limits**: The script automatically retries when Slack's API rate limits are hit. If it seems stuck, just let it wait. Do not spam the script.
