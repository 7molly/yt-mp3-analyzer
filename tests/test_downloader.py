"""Tests for the downloader wrapper that do not hit the network."""

from __future__ import annotations

from pathlib import Path

from app.downloader import DownloadOptions, MP3Downloader


def test_download_options_dataclass(tmp_path: Path) -> None:
    opts = DownloadOptions(url="https://example.com/x", output_dir=tmp_path)
    assert opts.audio_quality == "192"
    assert opts.filename_template.endswith(".%(ext)s")
    assert opts.output_dir == tmp_path


def test_progress_hook_emits_callbacks() -> None:
    progress_events: list[tuple[float, str]] = []
    log_events: list[str] = []

    dl = MP3Downloader(
        progress_cb=lambda pct, status: progress_events.append((pct, status)),
        log_cb=lambda line: log_events.append(line),
    )

    dl._on_progress(
        {
            "status": "downloading",
            "downloaded_bytes": 50,
            "total_bytes": 100,
            "speed": 1024 * 10,
            "eta": 5,
        }
    )
    dl._on_progress({"status": "finished"})

    assert progress_events, "progress callback should fire on 'downloading'"
    pct, _ = progress_events[0]
    assert 49.0 < pct < 51.0
    # 'finished' triggers the conversion log line.
    assert any("converting" in line.lower() for line in log_events)
