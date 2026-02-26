# Slack Snipe Bot Setup and Usage Guide

This script scans a specified Slack channel over a defined time period, pairs uploaded media (photos/videos) with user mentions, and outputs the statistics to JSON files. It also generates a manual review log for messages that require human verification.

## 1. Install Python
Your system must have Python installed to run this script.
* **Windows:** Download the installer from [python.org](https://www.python.org/downloads/). **Important:** Check the box that says "Add Python to PATH" during installation.
* **macOS:** Download the latest macOS installer from [python.org](https://www.python.org/downloads/macos/).

## 2. Create and Activate a Virtual Environment
A virtual environment isolates the script's dependencies from your system.
1. Open your terminal (Mac) or command prompt (Windows).
2. Navigate to the directory where you saved `snipe_parser.py`:
   `cd path/to/your/folder`
3. Create the virtual environment:
   * **Windows:** `python -m venv venv`
   * **Mac:** `python3 -m venv venv`
4. Activate the virtual environment:
   * **Windows:** `venv\Scripts\activate`
   * **Mac:** `source venv/bin/activate`
   *(You will see `(venv)` appear at the start of your command prompt when activated).*

## 3. Install Dependencies
With your virtual environment activated, install the required Slack SDK:
```bash
pip install slack_sdk
```
## 4. Usage
```bash
python snipe_parser.py --start "2026-02-25 23:00:00" --end "2026-02-25 23:15:00"
```

## 5. Output
The script generates two files in the same directory:

* **stats_YYYY-MM-DD_HH-MM-SS.json**: Contains the aggregated statistics for the time period in JSON format. It includes:
    * `snipes_done`: Number of successful snipes completed by each user.
    * `times_sniped`: Number of times each user was sniped.
for each member that was sniped or sniped someone else during the time period.

* **manual_review_YYYY-MM-DD_HH-MM-SS.json**: Contains a list of messages that require human verification (e.g., ambiguous mentions or media-only posts). A link is included with each message to view it in Slack.

## 6. Troubleshooting
* **Rate Limits**: The script automatically implements a retry mechanism for Slack API rate limits (429 errors). If you see warnings or errors, wait a couple minutes and try again. Do not spam the script.
* **Missing Dependencies**: If you see an error like `ModuleNotFoundError: No module named 'slack_sdk'`, make sure you have activated your virtual environment and installed the dependencies by running `pip install slack_sdk` as shown above.