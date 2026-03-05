# Slack Snipe Bot Setup and Usage Guide

This script scans a specified Slack channel over a defined time period, pairs uploaded media (photos/videos) with user mentions, and outputs the statistics to CSV files. It also generates a manual review log for messages that require human verification.

## 1. Install Python
Your system must have Python installed to run this script.
* **Windows:** Download the installer from [python.org](https://www.python.org/downloads/). **Important:** Check the box that says "Add Python to PATH" during installation.
* **macOS:** Download the latest macOS installer from [python.org](https://www.python.org/downloads/macos/).

## 2. Create and Activate a Virtual Environment
A virtual environment isolates the script's dependencies from your system.
1. Open your terminal (Mac) or command prompt (Windows).
2. Navigate to the directory where you saved `mortician.py`:
   `cd path/to/your/folder`
3. Create the virtual environment:
   * **Windows:** `python -m venv venv`
   * **Mac:** `python3 -m venv venv`
4. Activate the virtual environment:
   * **Windows:** `venv\Scripts\activate`
   * **Mac:** `source venv/bin/activate`
   *(You will see `(venv)` appear at the start of your command prompt when activated).*

## 3. Install Dependencies
With your virtual environment activated, install the required packages:
```bash
pip install slack_sdk python-dotenv
```

## 4. Configure Credentials
Copy the example environment file and fill in your values:
```bash
cp .env.example .env
```
Edit `.env` and set your `SLACK_BOT_TOKEN` and `CHANNEL_ID`. Never commit the `.env` file to version control.

## 5. Usage
```bash
python mortician.py --start "2026-02-25 23:00" --end "2026-02-25 23:15"
```

## 6. Output
The script generates two CSV files in the same directory:

* **stats_YYYY-MM-DD_HH-MM-SS.csv**: Aggregated statistics with columns: `name, snipes, sniped`
    * `snipes`: Number of successful snipes completed by each user.
    * `sniped`: Number of times each user was sniped.

* **manual_review_YYYY-MM-DD_HH-MM-SS.csv**: Messages requiring human verification with columns: `timestamp, sender, text, has_files, link`. A link is included with each message to view it in Slack.

## 7. Troubleshooting
* **Rate Limits**: The script automatically implements a retry mechanism for Slack API rate limits (429 errors). If you see warnings or errors, wait a couple minutes and try again. Do not spam the script.
* **Missing Dependencies**: If you see an error like `ModuleNotFoundError: No module named 'slack_sdk'`, make sure you have activated your virtual environment and installed the dependencies by running `pip install slack_sdk python-dotenv` as shown above.
* **Missing .env**: If you see an error about missing `SLACK_BOT_TOKEN` or `CHANNEL_ID`, make sure you've created a `.env` file from `.env.example` and filled in your credentials.
