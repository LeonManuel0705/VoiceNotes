from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from ..types import SAMPLE_RATE, Transcript, Word


class Whisper:
    name = "whisper-large-v3-turbo"
    label = "Whisper large v3 turbo"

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
        duration = audio.size / SAMPLE_RATE
        words: list[Word] = []
        with self._lock:
            self._load()
            segments, info = self._model.transcribe(
                audio,
                language=language,
                word_timestamps=True,
                vad_filter=True,
                condition_on_previous_text=False,
            )
            for segment in segments:
                words += [
                    Word(float(w.start), float(w.end), w.word.strip(), float(w.probability))
                    for w in segment.words
                ]
                if progress is not None:
                    progress(min(segment.end / duration, 1.0))
        return Transcript(
            words=tuple(words), language=language or info.language, duration=duration, engine=self.name
        )

    def _load(self) -> None:
        if self._model is None:
            from faster_whisper import WhisperModel

            self._model = WhisperModel(str(self._folder), device="auto", compute_type="auto")
