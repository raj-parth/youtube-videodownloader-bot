"""Unit tests for downloader utilities."""

from pathlib import Path

from downloader import (
    _build_ydl_opts,
    _get_cookiefile_path,
    format_duration,
    is_valid_youtube_url,
)


def test_is_valid_youtube_url() -> None:
    assert is_valid_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert is_valid_youtube_url("https://youtu.be/dQw4w9WgXcQ")
    assert is_valid_youtube_url("https://youtube.com/shorts/abc123XYZ")
    assert is_valid_youtube_url("https://m.youtube.com/watch?v=abc123")
    assert not is_valid_youtube_url("https://vimeo.com/123456")
    assert not is_valid_youtube_url("hello world")


def test_format_duration() -> None:
    assert format_duration(0) == "0:00"
    assert format_duration(65) == "1:05"
    assert format_duration(3661) == "1:01:01"


def test_build_ydl_opts_audio(tmp_path: Path) -> None:
    opts, is_audio = _build_ydl_opts("audio", tmp_path)
    assert is_audio is True
    assert opts["format"] == "bestaudio/best"
    assert opts["postprocessors"][0]["preferredcodec"] == "mp3"


def test_build_ydl_opts_video(tmp_path: Path) -> None:
    opts, is_audio = _build_ydl_opts("720p", tmp_path)
    assert is_audio is False
    assert "height<=720" in opts["format"]
    assert opts["merge_output_format"] == "mp4"


def test_get_cookiefile_path_from_env(monkeypatch, tmp_path: Path) -> None:
    cookie_file = tmp_path / "my_cookies.txt"
    cookie_file.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    monkeypatch.setenv("YOUTUBE_COOKIES_FILE", str(cookie_file))
    assert _get_cookiefile_path() == str(cookie_file)

