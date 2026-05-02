"""Audio analysis: musical key, tempo (BPM) and global detune in cents.

The implementation deliberately avoids machine-learning models so the
shipped Windows binary stays reasonably small.  Instead we use the
classic Krumhansl-Schmuckler key profiles for key detection,
:func:`librosa.beat.beat_track` for tempo and
:func:`librosa.estimate_tuning` for the detune offset.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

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


@dataclass
class AnalysisResult:
    """All analysis values for a single audio file."""

    key: str               # e.g. "A minor", "F# major"
    key_confidence: float  # correlation in -1..1
    bpm: float
    detune_cents: float    # negative = flat, positive = sharp
    duration_seconds: float
    sample_rate: int


def _correlate(profile: np.ndarray, chroma_mean: np.ndarray) -> Tuple[int, float]:
    """Return (best_root_index, correlation) for a given key profile.

    The chroma vector is rotated through all 12 semitones and Pearson's
    correlation is computed against ``profile``.  The rotation that
    yields the highest correlation identifies the tonic.
    """
    best_root = 0
    best_corr = -np.inf
    for root in range(12):
        rotated = np.roll(chroma_mean, -root)
        # Pearson correlation; both vectors have non-zero variance.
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


def analyze_file(
    path: str | Path,
    *,
    target_sr: int = 22050,
    max_duration: Optional[float] = None,
) -> AnalysisResult:
    """Analyze an audio file and return key, BPM and detune.

    ``max_duration`` (in seconds) limits how much audio is loaded — useful
    on very long files where the first few minutes are representative.
    """
    # Local import so the GUI can start before librosa is loaded — librosa
    # pulls in numba and llvmlite which are slow to import.
    import librosa

    y, sr = librosa.load(str(path), sr=target_sr, mono=True, duration=max_duration)
    if y.size == 0:
        raise ValueError(f"Audio file is empty or unreadable: {path}")

    duration = float(librosa.get_duration(y=y, sr=sr))

    # Tuning offset in fractional semitones (-0.5 .. 0.5) → cents.
    tuning_semitones = float(librosa.estimate_tuning(y=y, sr=sr))
    detune_cents = tuning_semitones * 100.0

    # Beat tracking.  beat_track may return a 0-d ndarray, hence float().
    tempo, _beats = librosa.beat.beat_track(y=y, sr=sr)
    bpm = float(np.atleast_1d(tempo)[0])

    # Chromagram for key detection.  CQT-based chroma is more robust to
    # timbre than STFT chroma and respects the estimated tuning.
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, tuning=tuning_semitones)
    key, confidence = detect_key_from_chroma(chroma)

    return AnalysisResult(
        key=key,
        key_confidence=confidence,
        bpm=bpm,
        detune_cents=detune_cents,
        duration_seconds=duration,
        sample_rate=sr,
    )


def format_result(result: AnalysisResult) -> str:
    """Human-readable summary for displaying in the GUI."""
    sign = "+" if result.detune_cents >= 0 else ""
    return (
        f"Key:    {result.key}  (confidence {result.key_confidence:0.2f})\n"
        f"BPM:    {result.bpm:0.1f}\n"
        f"Detune: {sign}{result.detune_cents:0.1f} cents from A=440\n"
        f"Length: {result.duration_seconds:0.1f} s @ {result.sample_rate} Hz"
    )
