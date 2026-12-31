from __future__ import annotations

import math
import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from ..onnx import onnxruntime
from ..types import SAMPLE_RATE, Transcript, Word
from .chunks import transcribe_chunks
from .words import Token, merge_tokens

MODEL_NAME = "nemo-parakeet-tdt-0.6b-v3"
MOST_THREADS = 6


class ParakeetOnnx:
    name = "parakeet-v3-onnx"
    label = "Parakeet v3"

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._model: Any = None
        self._lock = threading.Lock()

    def load(self) -> None:
        with self._lock:
            self._load()

    def unload(self) -> None:
        with self._lock:
            self._model = None

    def transcribe(
        self, audio: np.ndarray, language: str | None = None, progress: Callable[[float], None] | None = None
    ) -> Transcript:
        return transcribe_chunks(audio, self._listen, engine=self.name, language=language, progress=progress)

    def _load(self) -> None:
        if self._model is not None:
            return
        import onnx_asr

        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = min(MOST_THREADS, max(1, (os.cpu_count() or 2) // 2))
        self._model = onnx_asr.load_model(
            MODEL_NAME,
            self._folder,
            quantization="int8",
            sess_options=options,
            providers=["CPUExecutionProvider"],
        ).with_timestamps()

    def _listen(self, samples: np.ndarray) -> tuple[Word, ...]:
        with self._lock:
            self._load()
            result = self._model.recognize(samples, sample_rate=SAMPLE_RATE)
        parts = zip(result.tokens, result.timestamps, result.end_timestamps, result.logprobs, strict=True)
        return merge_tokens(Token(text, start, end, math.exp(score)) for text, start, end, score in parts)
