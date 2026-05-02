"""YouTube → MP3 download logic built on top of yt-dlp.

The :class:`MP3Downloader` is GUI-agnostic so it can be unit-tested or
reused outside CustomTkinter.  Progress and log messages are delivered
via simple callbacks supplied by the caller.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import yt_dlp


ProgressCallback = Callable[[float, str], None]
"""Signature: ``callback(percent, status_text)`` — percent in 0..100."""

LogCallback = Callable[[str], None]
"""Signature: ``callback(line)`` — appended to a log/console widget."""


@dataclass
class DownloadOptions:
    """User-controlled options for a single download job."""

    url: str
    output_dir: Path
    audio_quality: str = "192"  # kbps
    filename_template: str = "%(title)s.%(ext)s"
    ffmpeg_location: Optional[str] = None  # auto-detect if None
    extra_ydl_opts: dict = field(default_factory=dict)


@dataclass
class DownloadResult:
    """Information returned to the caller after a successful download."""

    output_path: Path
    title: str
    duration_seconds: Optional[float]
    uploader: Optional[str]


def _bundled_ffmpeg_dir() -> Optional[str]:
    """Return the directory of a bundled ffmpeg binary, if any.

    When the application is frozen by PyInstaller we ship ``ffmpeg.exe``
    next to the executable so users do not need to install ffmpeg
    separately.
    """
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidate = Path(meipass) / "ffmpeg"
            if candidate.exists() or (candidate.parent / "ffmpeg.exe").exists():
                return str(candidate.parent)
        exe_dir = Path(sys.executable).parent
        if (exe_dir / "ffmpeg.exe").exists() or (exe_dir / "ffmpeg").exists():
            return str(exe_dir)
    return None


class MP3Downloader:
    """Thin wrapper around yt-dlp configured for MP3 audio extraction."""

    def __init__(
        self,
        progress_cb: Optional[ProgressCallback] = None,
        log_cb: Optional[LogCallback] = None,
    ) -> None:
        self._progress_cb = progress_cb or (lambda _p, _s: None)
        self._log_cb = log_cb or (lambda _line: None)

    def download(self, options: DownloadOptions) -> DownloadResult:
        """Download ``options.url`` as an MP3 file.

        Raises :class:`yt_dlp.utils.DownloadError` on failure.
        """
        options.output_dir.mkdir(parents=True, exist_ok=True)

        ffmpeg_location = options.ffmpeg_location or _bundled_ffmpeg_dir()

        ydl_opts: dict = {
            "format": "bestaudio/best",
            "outtmpl": str(options.output_dir / options.filename_template),
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "progress_hooks": [self._on_progress],
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": options.audio_quality,
                }
            ],
        }
        if ffmpeg_location:
            ydl_opts["ffmpeg_location"] = ffmpeg_location
        ydl_opts.update(options.extra_ydl_opts)

        self._log_cb(f"Starting download: {options.url}")
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(options.url, download=True)
            if info is None:
                raise RuntimeError("yt-dlp returned no info for URL")
            # After post-processing the resulting file has an .mp3 suffix.
            base = ydl.prepare_filename(info)
            mp3_path = Path(os.path.splitext(base)[0] + ".mp3")

        self._log_cb(f"Saved: {mp3_path}")
        self._progress_cb(100.0, "Done")

        return DownloadResult(
            output_path=mp3_path,
            title=str(info.get("title") or mp3_path.stem),
            duration_seconds=info.get("duration"),
            uploader=info.get("uploader"),
        )

    # ------------------------------------------------------------------ helpers
    def _on_progress(self, d: dict) -> None:
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            downloaded = d.get("downloaded_bytes") or 0
            if total:
                pct = max(0.0, min(100.0, downloaded * 100.0 / total))
                speed = d.get("speed") or 0
                eta = d.get("eta")
                speed_kb = speed / 1024 if speed else 0
                txt = f"Downloading… {pct:0.1f}%  ({speed_kb:0.0f} KB/s, ETA {eta}s)"
                self._progress_cb(pct, txt)
            else:
                self._progress_cb(0.0, "Downloading…")
        elif status == "finished":
            self._log_cb("Download finished, converting to MP3…")
            self._progress_cb(95.0, "Converting to MP3…")
        elif status == "error":
            self._log_cb("Download error.")
