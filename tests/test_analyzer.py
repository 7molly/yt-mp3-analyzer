"""Smoke tests for the audio analyzer.

We synthesize a short, deterministic signal so the test runs quickly in
CI and does not require any audio fixtures on disk.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest


def _synth_chord_progression(
    sr: int = 22050,
    bpm: float = 120.0,
    beats: int = 32,
    detune_cents: float = 0.0,
) -> np.ndarray:
    """Generate a simple A-minor i–iv–v–i loop at ``bpm``.

    Each beat is one chord with a hard onset so the beat tracker has
    obvious peaks to lock onto.
    """
    chords = [
        [57, 60, 64],  # A minor (A, C, E)
        [62, 65, 69],  # D minor (D, F, A)
        [64, 67, 71],  # E minor (E, G, B)
        [57, 60, 64],  # A minor
    ]
    detune_factor = 2 ** (detune_cents / 1200.0)

    beat_seconds = 60.0 / bpm
    samples_per_beat = int(sr * beat_seconds)
    out = np.zeros(samples_per_beat * beats, dtype=np.float32)

    t_beat = np.arange(samples_per_beat) / sr
    envelope = np.exp(-t_beat * 6.0).astype(np.float32)

    for i in range(beats):
        chord = chords[i % len(chords)]
        beat_signal = np.zeros(samples_per_beat, dtype=np.float32)
        for midi in chord:
            freq = 440.0 * (2 ** ((midi - 69) / 12.0)) * detune_factor
            beat_signal += np.sin(2 * math.pi * freq * t_beat).astype(np.float32)
        beat_signal *= envelope / len(chord)
        start = i * samples_per_beat
        out[start : start + samples_per_beat] = beat_signal

    return out


@pytest.fixture(scope="module")
def synth_wav(tmp_path_factory) -> Path:
    soundfile = pytest.importorskip("soundfile")
    sr = 22050
    audio = _synth_chord_progression(sr=sr, bpm=120.0, beats=32)
    path = tmp_path_factory.mktemp("audio") / "synth.wav"
    soundfile.write(str(path), audio, sr)
    return path


def test_analyze_synth_signal(synth_wav: Path) -> None:
    pytest.importorskip("librosa")
    from app.analyzer import analyze_file

    result = analyze_file(synth_wav)

    candidates = [60.0, 120.0, 240.0]
    assert min(abs(result.bpm - c) for c in candidates) < 5.0, (
        f"BPM {result.bpm} not close to any of {candidates}"
    )

    # Key: A minor or its relative C major are both acceptable for this
    # progression (relative major shares the same chroma vector).
    assert result.key in {"A minor", "C major"}, result.key

    assert abs(result.detune_cents) < 15.0, result.detune_cents

    assert result.duration_seconds > 0
    assert result.sample_rate == 22050
    # Synth fixture is ~16 s, well under the default 120 s cap.
    assert result.truncated is False
    assert result.analyzed_seconds > 0


def test_analyze_detected_detune(tmp_path: Path) -> None:
    soundfile = pytest.importorskip("soundfile")
    pytest.importorskip("librosa")
    from app.analyzer import analyze_file

    sr = 22050
    audio = _synth_chord_progression(sr=sr, bpm=120.0, beats=16, detune_cents=30.0)
    path = tmp_path / "detuned.wav"
    soundfile.write(str(path), audio, sr)

    result = analyze_file(path)
    assert 15.0 <= result.detune_cents <= 45.0, result.detune_cents


def test_max_duration_truncates(tmp_path: Path) -> None:
    """``max_duration`` should cap how much audio is loaded."""
    soundfile = pytest.importorskip("soundfile")
    pytest.importorskip("librosa")
    from app.analyzer import analyze_file

    sr = 22050
    audio = _synth_chord_progression(sr=sr, bpm=120.0, beats=64)  # ~32 s
    path = tmp_path / "long.wav"
    soundfile.write(str(path), audio, sr)

    capped = analyze_file(path, max_duration=4.0)
    assert capped.truncated is True
    assert capped.analyzed_seconds <= 4.5
    assert capped.duration_seconds > 8.0  # full file is much longer

    full = analyze_file(path, max_duration=None)
    assert full.truncated is False
    assert full.analyzed_seconds >= full.duration_seconds - 0.5


def test_progress_callback_called(synth_wav: Path) -> None:
    pytest.importorskip("librosa")
    from app.analyzer import analyze_file

    events: list[tuple[float, str]] = []

    def cb(pct: float, status: str) -> None:
        events.append((pct, status))

    analyze_file(synth_wav, progress_cb=cb)

    assert events, "progress_cb was never called"
    percentages = [pct for pct, _ in events]
    assert percentages == sorted(percentages), "progress went backwards"
    assert percentages[-1] == pytest.approx(100.0)
    statuses = [s for _, s in events]
    assert any("tempo" in s.lower() for s in statuses)
    assert any("key" in s.lower() for s in statuses)


def test_prewarm_does_not_crash() -> None:
    pytest.importorskip("librosa")
    from app.analyzer import prewarm

    prewarm()  # synchronous; just must not raise


def test_format_result_has_all_fields() -> None:
    from app.analyzer import AnalysisResult, format_result

    summary = format_result(
        AnalysisResult(
            key="A minor",
            key_confidence=0.92,
            bpm=128.0,
            detune_cents=-12.3,
            duration_seconds=180.0,
            sample_rate=22050,
            analyzed_seconds=180.0,
            truncated=False,
        )
    )
    assert "A minor" in summary
    assert "128.0" in summary
    assert "-12.3" in summary
    assert "Analyzed first" not in summary  # not truncated


def test_format_result_truncated_note() -> None:
    from app.analyzer import AnalysisResult, format_result

    summary = format_result(
        AnalysisResult(
            key="F major",
            key_confidence=0.9,
            bpm=96.0,
            detune_cents=-2.0,
            duration_seconds=205.0,
            sample_rate=22050,
            analyzed_seconds=120.0,
            truncated=True,
        )
    )
    assert "Analyzed first 120" in summary
    assert "205" in summary
