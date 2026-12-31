from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from voicenotes.speakers.encoder import ReDimNetEncoder
from voicenotes.types import SAMPLE_RATE


class FakeSession:
    def __init__(self) -> None:
        self.heard: list[np.ndarray] = []

    def run(self, outputs, inputs):
        waveform = inputs["waveform"]
        self.heard.append(waveform)
        vector = np.zeros((1, ReDimNetEncoder.dimension), dtype=np.float32)
        vector[0, :2] = 40 * waveform.mean(), 40 * waveform.std()
        return [vector]


@pytest.fixture
def session(monkeypatch):
    fake = FakeSession()
    monkeypatch.setattr("onnxruntime.InferenceSession", lambda *args, **kwargs: fake)
    return fake


def noise(seconds: float, level: float = 0.0) -> np.ndarray:
    return np.random.default_rng(0).normal(level, 0.1, int(seconds * SAMPLE_RATE)).astype(np.float32)


def test_every_clip_is_heard_as_it_is_and_gives_one_vector_of_length_one(session):
    clips = [noise(seconds, level) for seconds, level in ((0.4, 0.3), (1.5, 0.2), (11.0, 0.1))]
    vectors = ReDimNetEncoder(Path("nowhere")).embed(clips)
    assert [waveform.shape for waveform in session.heard] == [(1, clip.size) for clip in clips]
    assert vectors.shape == (3, ReDimNetEncoder.dimension)
    assert np.linalg.norm(vectors, axis=1) == pytest.approx(np.ones(3))
    assert np.all(np.diff(vectors[:, 0]) < 0)


def test_without_clips_the_model_is_not_loaded(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the model was loaded")

    monkeypatch.setattr("onnxruntime.InferenceSession", refuse)
    assert ReDimNetEncoder(Path("nowhere")).embed([]).shape == (0, ReDimNetEncoder.dimension)
