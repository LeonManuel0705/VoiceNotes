from __future__ import annotations

import os
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from ..models import VOICE_ENCODER, ModelStore
from ..onnx import onnxruntime
from ..types import VoiceEncoder

MOST_THREADS = 4


def normalised(vectors: np.ndarray) -> np.ndarray:
    return vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-9)


class ReDimNetEncoder:
    name = VOICE_ENCODER.id
    dimension = 192

    def __init__(self, folder: Path) -> None:
        self._path = folder / VOICE_ENCODER.files[0].name
        self._session: Any = None
        self._lock = threading.Lock()

    def load(self) -> None:
        with self._lock:
            self._load()

    def unload(self) -> None:
        with self._lock:
            self._session = None

    def embed(self, clips: Sequence[np.ndarray]) -> np.ndarray:
        vectors = np.empty((len(clips), self.dimension), dtype=np.float32)
        if not clips:
            return vectors
        with self._lock:
            self._load()
            for row, clip in enumerate(clips):
                waveform = np.asarray(clip, dtype=np.float32)[None]
                vectors[row] = self._session.run(["embedding"], {"waveform": waveform})[0][0]
        return normalised(vectors)

    def _load(self) -> None:
        if self._session is not None:
            return
        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        options.intra_op_num_threads = min(MOST_THREADS, max(1, (os.cpu_count() or 2) // 2))
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self._session = onnxruntime.InferenceSession(
            str(self._path), options, providers=["CPUExecutionProvider"]
        )


def create_encoder(store: ModelStore) -> VoiceEncoder:
    return ReDimNetEncoder(store.path(VOICE_ENCODER))
