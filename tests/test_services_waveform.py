from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from voicenotes.audio.files import RecordingWriter
from voicenotes.services.waveform import signature_levels, waveform
from voicenotes.types import SAMPLE_RATE


def tone(*volumes: float, seconds: float = 1.0) -> np.ndarray:
    time = np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    return np.concatenate([np.sin(2 * np.pi * 200 * time) * volume for volume in volumes]).astype(np.float32)


def save(path: Path, audio: np.ndarray) -> Path:
    writer = RecordingWriter(path)
    writer.write(audio)
    writer.close()
    return path


def test_a_single_click_does_not_flatten_the_rest(tmp_path: Path) -> None:
    audio = tone(*[0.2] * 40)
    audio[16_000:16_020] = 1.0
    levels = waveform(save(tmp_path / "click.flac", audio), 40)
    assert min(levels) > 0.8


def test_quiet_and_loud_parts_differ(tmp_path: Path) -> None:
    levels = waveform(save(tmp_path / "steps.flac", tone(0.4, 0.2, 0.1, 0.0)), 4)
    assert levels == pytest.approx([1.0, 0.54, 0.27, 0.0], abs=0.06)


def test_a_silent_recording_stays_flat(tmp_path: Path) -> None:
    noise = np.random.default_rng(1).normal(0, 0.0005, SAMPLE_RATE * 3).astype(np.float32)
    assert max(waveform(save(tmp_path / "silence.flac", noise), 50)) < 0.35
    assert max(signature_levels(noise)) < 0.35


def test_more_bars_than_sound_is_fine(tmp_path: Path) -> None:
    levels = waveform(save(tmp_path / "blip.flac", tone(0.3, seconds=0.05)), 600)
    assert len(levels) == 600
    assert all(0 <= level <= 1 for level in levels)
    assert signature_levels(np.zeros(10, dtype=np.float32)) == [0.0] * 72
