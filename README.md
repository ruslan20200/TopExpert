
# TopExpert IELTS Diagnostic Test System

A complete MVP Telegram-based IELTS diagnostic test system with Admin and Test bots, AI evaluation (Gemini), and Google Sheets integration.

## Features

- **Admin Bot**: Manage candidate access, view results, and export to Google Sheets.
- **Test Bot**: Conducts IELTS diagnostic tests (Grammar, Writing, Speaking).
- **AI Evaluation**: Uses Google Gemini 1.5 Flash for writing and speaking assessment.
- **Multilingual**: Supports English, Russian, and Kazakh interfaces.
- **Anti-Cheat**: Timer enforcement and speed detection.
- **Data Storage**: SQLite database for persistence.

## Tech Stack

- Python 3.11
- python-telegram-bot v20
- Google Gemini API
- Google Sheets API (gspread)
- SQLite3

## Setup Instructions

### 1. Create Telegram Bots
1. Open Telegram and search for [@BotFather](https://t.me/botfather).
2. Create two bots: one for Admin and one for Testing.
3. Save the API tokens for both.

### 2. Get Gemini API Key
1. Go to [Google AI Studio](https://aistudio.google.com/).
2. Create a new API key.

### 3. Google Sheets Integration
1. Create a Google Cloud Project and enable the Google Sheets API.
2. Create a Service Account and download the JSON credentials file.
3. Create a new Google Sheet and share it with the service account email.
4. Copy the Sheet ID from the URL.

### 4. Configuration
Create a `.env` file in the root directory (copy from `.env.example`):
```env
ADMIN_BOT_TOKEN=your_admin_bot_token
TEST_BOT_TOKEN=your_test_bot_token
GEMINI_API_KEY=your_gemini_api_key
GOOGLE_SHEETS_ID=your_google_sheets_id
GOOGLE_CREDENTIALS_JSON=path/to/credentials.json
FIRST_ADMIN_TELEGRAM_ID=your_numeric_telegram_id
```

### 5. Run Locally
```bash
pip install -r requirements.txt
python -m topexpert.admin_bot & python -m topexpert.test_bot
```

## Deployment

This project is structured for deployment on [Railway.app](https://railway.app):
1. Create a new project on Railway.
2. Link your GitHub repository.
3. Add two services: one for `admin_bot.py` and one for `test_bot.py`.
4. Set the environment variables in the Railway dashboard.
5. Use a Volume for `topexpert.db` to ensure data persistence across restarts.
