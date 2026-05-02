"""Download tab: paste a YouTube URL and save it as MP3."""

from __future__ import annotations

import threading
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from app.downloader import DownloadOptions, MP3Downloader


DEFAULT_DIR = Path.home() / "Music" / "yt-mp3-analyzer"


class DownloadTab(ctk.CTkFrame):
    """CustomTkinter frame that drives :class:`MP3Downloader`."""

    def __init__(self, master, on_downloaded=None, **kwargs) -> None:
        super().__init__(master, **kwargs)
        # Callback fired with a Path to the freshly-downloaded mp3 so the
        # Analyze tab can pre-fill its file field.
        self._on_downloaded = on_downloaded
        self._build_widgets()

    # ------------------------------------------------------------------ layout
    def _build_widgets(self) -> None:
        self.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(self, text="YouTube URL:").grid(
            row=0, column=0, padx=(16, 8), pady=(16, 8), sticky="w"
        )
        self.url_var = ctk.StringVar()
        self.url_entry = ctk.CTkEntry(
            self, textvariable=self.url_var, placeholder_text="https://www.youtube.com/watch?v=…"
        )
        self.url_entry.grid(row=0, column=1, columnspan=2, padx=(0, 16), pady=(16, 8), sticky="ew")

        ctk.CTkLabel(self, text="Output folder:").grid(
            row=1, column=0, padx=(16, 8), pady=8, sticky="w"
        )
        self.dir_var = ctk.StringVar(value=str(DEFAULT_DIR))
        self.dir_entry = ctk.CTkEntry(self, textvariable=self.dir_var)
        self.dir_entry.grid(row=1, column=1, padx=(0, 8), pady=8, sticky="ew")
        ctk.CTkButton(self, text="Browse…", width=90, command=self._pick_dir).grid(
            row=1, column=2, padx=(0, 16), pady=8
        )

        ctk.CTkLabel(self, text="Quality (kbps):").grid(
            row=2, column=0, padx=(16, 8), pady=8, sticky="w"
        )
        self.quality_var = ctk.StringVar(value="192")
        self.quality_menu = ctk.CTkOptionMenu(
            self, values=["128", "192", "256", "320"], variable=self.quality_var, width=120
        )
        self.quality_menu.grid(row=2, column=1, padx=(0, 16), pady=8, sticky="w")

        self.download_btn = ctk.CTkButton(self, text="Download MP3", command=self._start_download)
        self.download_btn.grid(row=3, column=0, columnspan=3, padx=16, pady=(16, 8), sticky="ew")

        self.progress = ctk.CTkProgressBar(self)
        self.progress.set(0)
        self.progress.grid(row=4, column=0, columnspan=3, padx=16, pady=(8, 4), sticky="ew")

        self.status_var = ctk.StringVar(value="Idle")
        ctk.CTkLabel(self, textvariable=self.status_var, anchor="w").grid(
            row=5, column=0, columnspan=3, padx=16, pady=(0, 8), sticky="ew"
        )

        self.log = ctk.CTkTextbox(self, height=200)
        self.log.grid(row=6, column=0, columnspan=3, padx=16, pady=(8, 16), sticky="nsew")
        self.log.configure(state="disabled")
        self.grid_rowconfigure(6, weight=1)

    # ------------------------------------------------------------------ actions
    def _pick_dir(self) -> None:
        folder = filedialog.askdirectory(initialdir=self.dir_var.get() or str(Path.home()))
        if folder:
            self.dir_var.set(folder)

    def _append_log(self, line: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _set_progress(self, pct: float, status: str) -> None:
        self.progress.set(pct / 100.0)
        self.status_var.set(status)

    def _start_download(self) -> None:
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("yt-mp3-analyzer", "Please paste a YouTube URL.")
            return

        out_dir = Path(self.dir_var.get().strip() or str(DEFAULT_DIR))
        quality = self.quality_var.get()

        self.download_btn.configure(state="disabled")
        self._set_progress(0, "Starting…")

        def worker() -> None:
            downloader = MP3Downloader(
                progress_cb=lambda p, s: self.after(0, self._set_progress, p, s),
                log_cb=lambda line: self.after(0, self._append_log, line),
            )
            try:
                result = downloader.download(
                    DownloadOptions(url=url, output_dir=out_dir, audio_quality=quality)
                )
            except Exception as exc:  # noqa: BLE001 — surface any yt-dlp failure
                self.after(0, self._append_log, f"ERROR: {exc}")
                self.after(0, self._set_progress, 0, "Failed")
                self.after(0, lambda: messagebox.showerror("Download failed", str(exc)))
            else:
                self.after(0, self._append_log, f"Saved to {result.output_path}")
                self.after(0, self._set_progress, 100, f"Saved: {result.output_path.name}")
                if self._on_downloaded:
                    self.after(0, self._on_downloaded, result.output_path)
            finally:
                self.after(0, lambda: self.download_btn.configure(state="normal"))

        threading.Thread(target=worker, daemon=True).start()
