# @DownloadCutie99_bot — YouTube Video Downloader Bot

A Telegram bot built with `python-telegram-bot`, `yt-dlp`, and `FFmpeg` that downloads YouTube videos (720p, 480p, 360p MP4) or extracts MP3 audio.

## Setup

1. Create and activate the virtual environment (already created if you used the setup):
   ```powershell
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and add your Telegram bot token from `@BotFather`:
   ```powershell
   Copy-Item .env.example .env
   ```
   Edit `.env` and set `TELEGRAM_BOT_TOKEN=...`.
3. Run the bot:
   ```powershell
   .\.venv\Scripts\python.exe bot.py
   ```

## Notes
- Telegram's standard Bot API limits uploaded files to **50 MB**. If a video exceeds 50 MB, the bot notifies you and suggests selecting `360p` or `Audio (MP3)`.
