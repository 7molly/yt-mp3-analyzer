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
    # A minor chord progression in MIDI: Am, Dm, Em, Am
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
    # Sharp percussive envelope so the beat tracker has clear onsets.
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

    # Tempo: tolerate harmonic ambiguity (60 / 120 / 240).
    candidates = [60.0, 120.0, 240.0]
    assert min(abs(result.bpm - c) for c in candidates) < 5.0, (
        f"BPM {result.bpm} not close to any of {candidates}"
    )

    # Key: A minor or its relative C major are both acceptable for this
    # progression (relative major shares the same chroma vector).
    assert result.key in {"A minor", "C major"}, result.key

    # No detune introduced → expect close to 0 cents.
    assert abs(result.detune_cents) < 15.0, result.detune_cents

    assert result.duration_seconds > 0
    assert result.sample_rate == 22050


def test_analyze_detected_detune(tmp_path: Path) -> None:
    soundfile = pytest.importorskip("soundfile")
    pytest.importorskip("librosa")
    from app.analyzer import analyze_file

    sr = 22050
    audio = _synth_chord_progression(sr=sr, bpm=120.0, beats=16, detune_cents=30.0)
    path = tmp_path / "detuned.wav"
    soundfile.write(str(path), audio, sr)

    result = analyze_file(path)
    # estimate_tuning rounds to 1-cent resolution by default; allow +/-15.
    assert 15.0 <= result.detune_cents <= 45.0, result.detune_cents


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
        )
    )
    assert "A minor" in summary
    assert "128.0" in summary
    assert "-12.3" in summary
