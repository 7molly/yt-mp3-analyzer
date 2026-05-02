"""Audio analysis: musical key, tempo (BPM) and global detune in cents.

The implementation deliberately avoids machine-learning models so the
shipped Windows binary stays reasonably small.  Instead we use the
classic Krumhansl-Schmuckler key profiles for key detection,
:func:`librosa.beat.beat_track` for tempo and
:func:`librosa.estimate_tuning` for the detune offset.

Performance notes
-----------------
The first call to any librosa function in a Python process triggers
heavy numba JIT compilation — typically 1-2 s per kernel.  To hide that
latency from the GUI thread call :func:`prewarm` once at application
startup (e.g. from a daemon thread); subsequent :func:`analyze_file`
calls then run in well under a second on a few minutes of audio.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Tuple

import numpy as np


# Krumhansl & Kessler (1982) key profiles.  Major/minor templates that we
# correlate against the chroma vector derived from the audio.
_KS_MAJOR = np.array(
    [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
)
_KS_MINOR = np.array(
    [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
)

_PITCH_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

#: Default cap on how much audio is loaded.  Two minutes is plenty for
#: stable key + tempo estimation on most tracks while keeping the
#: warm-cache analysis well under one second.
DEFAULT_MAX_DURATION_SECONDS: float = 120.0


ProgressCallback = Callable[[float, str], None]
"""``callback(percent, status_text)`` — percent in 0..100."""


@dataclass
class AnalysisResult:
    """All analysis values for a single audio file."""

    key: str               # e.g. "A minor", "F# major"
    key_confidence: float  # correlation in -1..1
    bpm: float
    detune_cents: float    # negative = flat, positive = sharp
    duration_seconds: float
    sample_rate: int
    analyzed_seconds: float  # how much of the file was actually loaded
    truncated: bool          # True if analyzed_seconds < duration_seconds


def _correlate(profile: np.ndarray, chroma_mean: np.ndarray) -> Tuple[int, float]:
    """Return (best_root_index, correlation) for a given key profile."""
    best_root = 0
    best_corr = -np.inf
    for root in range(12):
        rotated = np.roll(chroma_mean, -root)
        corr = float(np.corrcoef(profile, rotated)[0, 1])
        if corr > best_corr:
            best_corr = corr
            best_root = root
    return best_root, best_corr


def detect_key_from_chroma(chroma: np.ndarray) -> Tuple[str, float]:
    """Detect the most likely key from a chromagram (12 x N)."""
    chroma_mean = chroma.mean(axis=1)
    if chroma_mean.sum() == 0:
        return "Unknown", 0.0

    major_root, major_corr = _correlate(_KS_MAJOR, chroma_mean)
    minor_root, minor_corr = _correlate(_KS_MINOR, chroma_mean)

    if major_corr >= minor_corr:
        return f"{_PITCH_NAMES[major_root]} major", major_corr
    return f"{_PITCH_NAMES[minor_root]} minor", minor_corr


def prewarm() -> None:
    """Trigger librosa import + numba JIT compilation on a tiny signal.

    Safe to call from any thread; intended for a daemon at app startup so
    the user does not pay the JIT cost on their first real analysis.
    Failures are swallowed — pre-warming is a best-effort optimisation.
    """
    try:
        import librosa  # noqa: F401 — needed to trigger import side-effects

        sr = 22050
        # 1 second of pink-ish noise — exercises onset, beat, chroma, tuning
        rng = np.random.default_rng(0)
        y = rng.standard_normal(sr).astype(np.float32) * 0.05
        librosa.estimate_tuning(y=y, sr=sr)
        librosa.beat.beat_track(y=y, sr=sr)
        librosa.feature.chroma_stft(y=y, sr=sr)
    except Exception:  # noqa: BLE001 — pre-warm must never crash the app
        pass


def analyze_file(
    path: str | Path,
    *,
    target_sr: int = 22050,
    max_duration: Optional[float] = DEFAULT_MAX_DURATION_SECONDS,
    progress_cb: Optional[ProgressCallback] = None,
) -> AnalysisResult:
    """Analyze an audio file and return key, BPM and detune.

    Parameters
    ----------
    path
        Audio file readable by librosa / soundfile / audioread.
    target_sr
        Resample to this rate.  22 050 Hz is fine for music analysis.
    max_duration
        Cap, in seconds, on how much audio is loaded from the start of
        the file.  ``None`` analyses the entire file.  Defaults to
        :data:`DEFAULT_MAX_DURATION_SECONDS`.
    progress_cb
        Optional ``(percent, status)`` callback fired between stages.
    """
    import librosa  # local import keeps GUI startup snappy

    cb = progress_cb or (lambda _p, _s: None)

    cb(5.0, "Loading audio…")
    y, sr = librosa.load(str(path), sr=target_sr, mono=True, duration=max_duration)
    if y.size == 0:
        raise ValueError(f"Audio file is empty or unreadable: {path}")

    analyzed_seconds = float(librosa.get_duration(y=y, sr=sr))
    full_duration = float(librosa.get_duration(path=str(path)))
    truncated = max_duration is not None and analyzed_seconds + 0.5 < full_duration

    cb(35.0, "Estimating tuning…")
    tuning_semitones = float(librosa.estimate_tuning(y=y, sr=sr))
    detune_cents = tuning_semitones * 100.0

    cb(55.0, "Detecting tempo…")
    tempo, _beats = librosa.beat.beat_track(y=y, sr=sr)
    bpm = float(np.atleast_1d(tempo)[0])

    cb(80.0, "Detecting key…")
    # STFT chroma is ~3-5x faster than CQT chroma at the same accuracy
    # for this use-case (global key estimation, not per-frame chord ID).
    chroma = librosa.feature.chroma_stft(y=y, sr=sr, tuning=tuning_semitones)
    key, confidence = detect_key_from_chroma(chroma)

    cb(100.0, "Done")

    return AnalysisResult(
        key=key,
        key_confidence=confidence,
        bpm=bpm,
        detune_cents=detune_cents,
        duration_seconds=full_duration,
        sample_rate=sr,
        analyzed_seconds=analyzed_seconds,
        truncated=truncated,
    )


def format_result(result: AnalysisResult) -> str:
    """Human-readable summary for displaying in the GUI."""
    sign = "+" if result.detune_cents >= 0 else ""
    body = (
        f"Key:    {result.key}  (confidence {result.key_confidence:0.2f})\n"
        f"BPM:    {result.bpm:0.1f}\n"
        f"Detune: {sign}{result.detune_cents:0.1f} cents from A=440\n"
        f"Length: {result.duration_seconds:0.1f} s @ {result.sample_rate} Hz"
    )
    if result.truncated:
        body += (
            f"\nAnalyzed first {result.analyzed_seconds:0.0f} s of "
            f"{result.duration_seconds:0.0f} s "
            f"(enable 'Analyze full track' to use the entire file)."
        )
    return body
