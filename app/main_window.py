"""Top-level CustomTkinter window that hosts the Download / Analyze tabs."""

from __future__ import annotations

import threading
from pathlib import Path

import customtkinter as ctk

from app.analyzer import prewarm
from app.tabs.analyze_tab import AnalyzeTab
from app.tabs.download_tab import DownloadTab


APP_NAME = "yt-mp3-analyzer"
APP_VERSION = "0.1.0"


class App(ctk.CTk):
    """Main application window."""

    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME} {APP_VERSION}")
        self.geometry("780x680")
        self.minsize(640, 560)

        self.tabview = ctk.CTkTabview(self)
        self.tabview.pack(expand=True, fill="both", padx=12, pady=12)

        self.tabview.add("Download MP3")
        self.tabview.add("Analyze (Key / BPM / Detune)")

        self.analyze_tab = AnalyzeTab(self.tabview.tab("Analyze (Key / BPM / Detune)"))
        self.analyze_tab.pack(expand=True, fill="both")

        self.download_tab = DownloadTab(
            self.tabview.tab("Download MP3"),
            on_downloaded=self._on_downloaded,
        )
        self.download_tab.pack(expand=True, fill="both")

        # Pre-warm librosa + numba JIT on a daemon thread so the user does
        # not pay the 2-3 s cold-start cost on their first analysis.
        threading.Thread(target=prewarm, daemon=True, name="librosa-prewarm").start()

    def _on_downloaded(self, mp3_path: Path) -> None:
        """Pre-fill the Analyze tab and switch to it."""
        self.analyze_tab.set_file(mp3_path)
        self.tabview.set("Analyze (Key / BPM / Detune)")


def main() -> None:
    ctk.set_appearance_mode("Dark")
    ctk.set_default_color_theme("blue")
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
