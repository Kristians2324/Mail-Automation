# Gmail to Google Drive Homework Automation (Ollama)

This Python script automatically monitors a Gmail account for homework submissions, verifies them using a local Ollama AI model (DeepSeek), and saves valid submissions to Google Drive.

## Features
- **Gmail Integration**: Polls for unread emails with specific subject lines.
- **AI Filtering**: Uses local Ollama (`deepseek-r1:14b`) to evaluate if attachments are homework.
- **Google Drive Upload**: Automatically saves files to a designated folder.
- **Auto-Reply**: Sends a confirmation email back to the sender.

## Setup

### 1. Prerequisites
- Python 3.x
- [Ollama](https://ollama.com/) with `deepseek-r1:14b` pulled
- A Google Cloud Project with Gmail and Drive APIs enabled

### 2. Installation
1. Clone this repository.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

### 3. Google Credentials
1. Obtain a `credentials.json` file from your Google Cloud Console (Desktop application client).
2. Place `credentials.json` in the root directory.
3. The first time you run the script, it will prompt you to authorize in your browser.

### 4. Running the Script
```bash
python main.py
```

## Security Note
This project contains a `.gitignore` to prevent `credentials.json` and `token.json` from being committed. **Never share these files.**
