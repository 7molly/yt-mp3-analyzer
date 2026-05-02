"""Analyze tab: pick an audio file and detect key, BPM, and detune."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk


SUPPORTED_EXTS = (".mp3", ".wav", ".flac", ".m4a", ".ogg", ".opus", ".aiff", ".aif")


class AnalyzeTab(ctk.CTkFrame):
    """CustomTkinter frame that runs :func:`app.analyzer.analyze_file`."""

    def __init__(self, master, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self._build_widgets()

    # ------------------------------------------------------------------ layout
    def _build_widgets(self) -> None:
        self.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(self, text="Audio file:").grid(
            row=0, column=0, padx=(16, 8), pady=(16, 8), sticky="w"
        )
        self.path_var = ctk.StringVar()
        self.path_entry = ctk.CTkEntry(
            self, textvariable=self.path_var, placeholder_text="Pick an MP3/WAV/FLAC file…"
        )
        self.path_entry.grid(row=0, column=1, padx=(0, 8), pady=(16, 8), sticky="ew")
        ctk.CTkButton(self, text="Browse…", width=90, command=self._pick_file).grid(
            row=0, column=2, padx=(0, 16), pady=(16, 8)
        )

        # Optional toggle: analyse the entire file (slow on long tracks).
        self.full_track_var = ctk.BooleanVar(value=False)
        self.full_track_chk = ctk.CTkCheckBox(
            self,
            text="Analyze full track (slower, defaults to first 120 s)",
            variable=self.full_track_var,
        )
        self.full_track_chk.grid(row=1, column=0, columnspan=3, padx=16, pady=(0, 8), sticky="w")

        self.analyze_btn = ctk.CTkButton(self, text="Analyze", command=self._start_analysis)
        self.analyze_btn.grid(row=2, column=0, columnspan=3, padx=16, pady=(8, 8), sticky="ew")

        # Determinate progress bar driven by stage callbacks.
        self.progress = ctk.CTkProgressBar(self)
        self.progress.grid(row=3, column=0, columnspan=3, padx=16, pady=(8, 4), sticky="ew")
        self.progress.set(0)

        self.status_var = ctk.StringVar(value="Idle")
        ctk.CTkLabel(self, textvariable=self.status_var, anchor="w").grid(
            row=4, column=0, columnspan=3, padx=16, pady=(0, 8), sticky="ew"
        )

        # Result panel — three big values in a row plus a details textbox.
        self.results_frame = ctk.CTkFrame(self)
        self.results_frame.grid(row=5, column=0, columnspan=3, padx=16, pady=(8, 8), sticky="ew")
        for col in range(3):
            self.results_frame.grid_columnconfigure(col, weight=1)

        self.key_value = self._make_metric(self.results_frame, "Key", "—", column=0)
        self.bpm_value = self._make_metric(self.results_frame, "BPM", "—", column=1)
        self.detune_value = self._make_metric(self.results_frame, "Detune", "—", column=2)

        self.details = ctk.CTkTextbox(self, height=180)
        self.details.grid(row=6, column=0, columnspan=3, padx=16, pady=(8, 16), sticky="nsew")
        self.details.configure(state="disabled")
        self.grid_rowconfigure(6, weight=1)

    @staticmethod
    def _make_metric(parent, label: str, default: str, *, column: int) -> ctk.StringVar:
        var = ctk.StringVar(value=default)
        cell = ctk.CTkFrame(parent, corner_radius=12)
        cell.grid(row=0, column=column, padx=8, pady=8, sticky="nsew")
        ctk.CTkLabel(cell, text=label, font=ctk.CTkFont(size=12, weight="bold")).pack(
            padx=12, pady=(8, 0)
        )
        ctk.CTkLabel(cell, textvariable=var, font=ctk.CTkFont(size=22)).pack(padx=12, pady=(0, 8))
        return var

    # -------------------------------------------------------------------- API
    def set_file(self, path: Path) -> None:
        """Used by the Download tab to hand off the freshly-saved MP3."""
        self.path_var.set(str(path))

    # ------------------------------------------------------------------ actions
    def _pick_file(self) -> None:
        filename = filedialog.askopenfilename(
            title="Select audio file",
            filetypes=[
                ("Audio files", " ".join(f"*{ext}" for ext in SUPPORTED_EXTS)),
                ("All files", "*.*"),
            ],
        )
        if filename:
            self.path_var.set(filename)

    def _set_details(self, text: str) -> None:
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", text)
        self.details.configure(state="disabled")

    def _set_progress(self, pct: float, status: str) -> None:
        self.progress.set(max(0.0, min(100.0, pct)) / 100.0)
        self.status_var.set(status)

    def _start_analysis(self) -> None:
        path = self.path_var.get().strip()
        if not path:
            messagebox.showwarning("yt-mp3-analyzer", "Please pick an audio file first.")
            return
        if not Path(path).exists():
            messagebox.showerror("yt-mp3-analyzer", f"File not found: {path}")
            return

        analyze_full = bool(self.full_track_var.get())

        self.analyze_btn.configure(state="disabled")
        self._set_progress(0, "Starting…")
        self.key_value.set("…")
        self.bpm_value.set("…")
        self.detune_value.set("…")
        self._set_details("")

        def worker() -> None:
            from app.analyzer import (
                DEFAULT_MAX_DURATION_SECONDS,
                analyze_file,
                format_result,
            )

            max_dur = None if analyze_full else DEFAULT_MAX_DURATION_SECONDS

            def on_progress(pct: float, status: str) -> None:
                self.after(0, self._set_progress, pct, status)

            t0 = time.perf_counter()
            try:
                result = analyze_file(path, max_duration=max_dur, progress_cb=on_progress)
            except Exception as exc:  # noqa: BLE001
                self.after(0, self._on_failure, exc)
                return

            elapsed = time.perf_counter() - t0
            summary = format_result(result) + f"\nAnalysis took {elapsed:0.1f} s."
            self.after(0, self._on_success, result, summary)

        threading.Thread(target=worker, daemon=True).start()

    def _on_success(self, result, summary: str) -> None:
        self._set_progress(100, "Done")
        self.key_value.set(result.key)
        self.bpm_value.set(f"{result.bpm:0.1f}")
        sign = "+" if result.detune_cents >= 0 else ""
        self.detune_value.set(f"{sign}{result.detune_cents:0.1f}¢")
        self._set_details(summary)
        self.analyze_btn.configure(state="normal")

    def _on_failure(self, exc: BaseException) -> None:
        self._set_progress(0, "Failed")
        self._set_details(f"ERROR: {exc}")
        self.analyze_btn.configure(state="normal")
        messagebox.showerror("Analysis failed", str(exc))
