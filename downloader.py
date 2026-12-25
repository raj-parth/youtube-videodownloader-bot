"""YouTube downloading and metadata utilities powered by yt-dlp."""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yt_dlp

# Telegram Bot API standard upload limit is 50 MB.
TELEGRAM_MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024

YOUTUBE_URL_PATTERN = re.compile(
    r"^(https?://)?(www\.|m\.|music\.)?(youtube\.com/(watch\?v=|shorts/|embed/|live/)|youtu\.be/)[\w-]+",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class VideoInfo:
    """Basic metadata for a YouTube video."""

    title: str
    duration_seconds: int
    uploader: str
    webpage_url: str


@dataclass(frozen=True)
class DownloadResult:
    """Result of a completed download."""

    file_path: Path
    title: str
    is_audio: bool
    file_size_bytes: int


def is_valid_youtube_url(text: str) -> bool:
    """Return True if the given text starts with a valid YouTube URL."""
    return bool(YOUTUBE_URL_PATTERN.match(text.strip()))


def format_duration(seconds: int) -> str:
    """Format duration in seconds as MM:SS or HH:MM:SS."""
    if seconds <= 0:
        return "0:00"
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def _get_cookiefile_path() -> str | None:
    """Return path to a Netscape cookies.txt file if configured."""
    cookies_file = os.getenv("YOUTUBE_COOKIES_FILE", "").strip()
    if cookies_file and Path(cookies_file).is_file():
        return cookies_file

    default_file = Path("cookies.txt")
    if default_file.is_file():
        return str(default_file)

    cookies_content = os.getenv("YOUTUBE_COOKIES", "").strip()
    if cookies_content:
        target = Path(tempfile.gettempdir()) / "ytbot_cookies.txt"
        target.write_text(cookies_content + "\n", encoding="utf-8")
        return str(target)

    return None


def _extract_info_sync(url: str) -> VideoInfo:
    ydl_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    cookiefile = _get_cookiefile_path()
    if cookiefile:
        ydl_opts["cookiefile"] = cookiefile
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)
        if not info:
            raise ValueError("Could not retrieve video information.")
        return VideoInfo(
            title=str(info.get("title") or "YouTube Video"),
            duration_seconds=int(info.get("duration") or 0),
            uploader=str(info.get("uploader") or "Unknown"),
            webpage_url=str(info.get("webpage_url") or url),
        )


async def get_video_info(url: str) -> VideoInfo:
    """Asynchronously fetch YouTube video metadata."""
    return await asyncio.to_thread(_extract_info_sync, url)


def _build_ydl_opts(quality: str, output_dir: Path) -> tuple[dict[str, Any], bool]:
    outtmpl = str(output_dir / "%(title).80s.%(ext)s")
    base_opts: dict[str, Any] = {
        "outtmpl": outtmpl,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": True,
    }
    cookiefile = _get_cookiefile_path()
    if cookiefile:
        base_opts["cookiefile"] = cookiefile

    if quality == "audio":
        base_opts["format"] = "bestaudio/best"
        base_opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ]
        return base_opts, True

    height_map = {
        "720p": 720,
        "480p": 480,
        "360p": 360,
    }
    max_height = height_map.get(quality)
    if max_height is not None:
        base_opts["format"] = (
            f"bestvideo[height<={max_height}][ext=mp4]+bestaudio[ext=m4a]/"
            f"best[height<={max_height}][ext=mp4]/best[height<={max_height}]"
        )
    else:
        # 'best' within Telegram's 50 MB limit when possible
        base_opts["format"] = (
            "bestvideo[filesize<48M][ext=mp4]+bestaudio[ext=m4a]/"
            "best[filesize<48M][ext=mp4]/bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best"
        )
    base_opts["merge_output_format"] = "mp4"
    return base_opts, False


def _download_sync(url: str, quality: str, temp_dir: Path) -> DownloadResult:
    ydl_opts, is_audio = _build_ydl_opts(quality, temp_dir)
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        if not info:
            raise ValueError("Download failed: no metadata returned.")
        title = str(info.get("title") or "YouTube Media")

    files = [p for p in temp_dir.iterdir() if p.is_file()]
    if not files:
        raise FileNotFoundError("Downloaded file was not created.")

    # Pick the largest file in case any intermediate files remain
    file_path = max(files, key=lambda p: p.stat().st_size)
    size_bytes = file_path.stat().st_size
    return DownloadResult(
        file_path=file_path,
        title=title,
        is_audio=is_audio,
        file_size_bytes=size_bytes,
    )


async def download_media(url: str, quality: str) -> tuple[DownloadResult, Path]:
    """Download YouTube video or audio into a temporary directory.

    Returns a tuple of (DownloadResult, temp_dir). Caller should clean up temp_dir.
    """
    temp_dir = Path(tempfile.mkdtemp(prefix="ytbot_"))
    try:
        result = await asyncio.to_thread(_download_sync, url, quality, temp_dir)
        return result, temp_dir
    except Exception:
        # Clean up immediately if download fails
        for item in temp_dir.glob("*"):
            try:
                os.remove(item)
            except OSError:
                pass
        try:
            temp_dir.rmdir()
        except OSError:
            pass
        raise
