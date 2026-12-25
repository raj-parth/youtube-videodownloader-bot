"""Telegram bot entrypoint for @DownloadCutie99_bot."""

from __future__ import annotations

import logging
import os
import shutil
import uuid
from pathlib import Path

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from downloader import (
    TELEGRAM_MAX_FILE_SIZE_BYTES,
    download_media,
    format_duration,
    get_video_info,
    is_valid_youtube_url,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# In-memory map of short token -> YouTube URL (callback_data has a 64-byte limit).
PENDING_URLS: dict[str, str] = {}


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command."""
    if not update.message:
        return
    await update.message.reply_text(
        "Hi! I'm @DownloadCutie99_bot.\n\n"
        "Send me any YouTube link (video or Shorts) and choose your preferred quality "
        "(720p, 480p, 360p, or MP3 audio)."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help command."""
    if not update.message:
        return
    await update.message.reply_text(
        "How to use:\n"
        "1. Paste a YouTube URL.\n"
        "2. Pick a format from the buttons.\n"
        "3. Wait for the download and upload.\n\n"
        "Note: Telegram bots can upload files up to 50 MB. For longer videos, "
        "choose 360p or Audio (MP3)."
    )


async def handle_url_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle incoming text messages and check for YouTube URLs."""
    if not update.message or not update.message.text:
        return

    text = update.message.text.strip()
    if not is_valid_youtube_url(text):
        await update.message.reply_text(
            "Please send a valid YouTube link (e.g., https://www.youtube.com/watch?v=... or https://youtu.be/...)."
        )
        return

    status_msg = await update.message.reply_text("Fetching video info...")
    try:
        info = await get_video_info(text)
    except Exception as exc:
        logger.exception("Failed to fetch video info for %s", text)
        await status_msg.edit_text(
            f"Could not fetch video info: {exc}",
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
        return

    token = uuid.uuid4().hex[:10]
    PENDING_URLS[token] = info.webpage_url

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("720p MP4", callback_data=f"dl|{token}|720p"),
                InlineKeyboardButton("480p MP4", callback_data=f"dl|{token}|480p"),
            ],
            [
                InlineKeyboardButton("360p MP4", callback_data=f"dl|{token}|360p"),
                InlineKeyboardButton("Audio (MP3)", callback_data=f"dl|{token}|audio"),
            ],
        ]
    )

    duration_str = format_duration(info.duration_seconds)
    await status_msg.edit_text(
        f"{info.title}\n"
        f"Channel: {info.uploader}\n"
        f"Duration: {duration_str}\n\n"
        "Choose a format:",
        reply_markup=keyboard,
    )


async def handle_download_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle format selection button clicks."""
    query = update.callback_query
    if not query or not query.data:
        return

    await query.answer()

    parts = query.data.split("|")
    if len(parts) != 3 or parts[0] != "dl":
        return

    _, token, quality = parts
    url = PENDING_URLS.get(token)
    if not url:
        await query.edit_message_text("This request expired. Please send the link again.")
        return

    await query.edit_message_text(f"Downloading ({quality})... Please wait.")

    temp_dir: Path | None = None
    try:
        result, temp_dir = await download_media(url, quality)

        if result.file_size_bytes > TELEGRAM_MAX_FILE_SIZE_BYTES:
            size_mb = result.file_size_bytes / (1024 * 1024)
            await query.edit_message_text(
                f"File is {size_mb:.1f} MB, which exceeds Telegram's 50 MB bot upload limit.\n"
                "Try a lower video resolution (360p) or Audio (MP3)."
            )
            return

        await query.edit_message_text("Uploading to Telegram...")
        chat_id = query.message.chat_id if query.message else None
        if chat_id is None:
            return

        action = ChatAction.UPLOAD_VOICE if result.is_audio else ChatAction.UPLOAD_VIDEO
        await context.bot.send_chat_action(chat_id=chat_id, action=action)

        with result.file_path.open("rb") as media_file:
            if result.is_audio:
                await context.bot.send_audio(
                    chat_id=chat_id,
                    audio=media_file,
                    title=result.title,
                )
            else:
                await context.bot.send_video(
                    chat_id=chat_id,
                    video=media_file,
                    caption=result.title,
                    supports_streaming=True,
                )

        await query.delete_message()
    except Exception as exc:
        logger.exception("Download/upload failed for %s (%s)", url, quality)
        await query.edit_message_text(f"Download failed: {exc}")
    finally:
        if temp_dir and temp_dir.exists():
            shutil.rmtree(temp_dir, ignore_errors=True)


def main() -> None:
    """Load configuration and start polling."""
    load_dotenv()
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token or token == "your_bot_token_here":
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN is missing. Copy .env.example to .env and set your BotFather token."
        )

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_url_message))
    app.add_handler(CallbackQueryHandler(handle_download_callback, pattern=r"^dl\|"))

    logger.info("Starting @DownloadCutie99_bot...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
