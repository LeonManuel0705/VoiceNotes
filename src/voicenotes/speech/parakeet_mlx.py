from __future__ import annotations

import math
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from ..types import Transcript, Word
from .chunks import transcribe_chunks
from .words import Token, merge_tokens

CACHE_BYTES = 256 * 1024 * 1024
DOUBT_PER_ENTROPY = 0.5


class ParakeetMlx:
    name = "parakeet-v3-mlx"
    label = "Parakeet v3"

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._model: Any = None
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="parakeet")

    def load(self) -> None:
        self._thread.submit(self._load).result()

    def unload(self) -> None:
        self._thread.submit(self._unload).result()

    def transcribe(
        self, audio: np.ndarray, language: str | None = None, progress: Callable[[float], None] | None = None
    ) -> Transcript:
        return transcribe_chunks(
            audio,
            lambda samples: self._thread.submit(self._listen, samples).result(),
            engine=self.name,
            language=language,
            progress=progress,
        )

    def _load(self) -> None:
        if self._model is not None:
            return
        import mlx.core as mx
        from parakeet_mlx import from_pretrained

        mx.set_cache_limit(CACHE_BYTES)
        self._model = from_pretrained(str(self._folder))
        mx.eval(self._model.parameters())

    def _unload(self) -> None:
        if self._model is None:
            return
        import mlx.core as mx

        self._model = None
        mx.clear_cache()

    def _listen(self, samples: np.ndarray) -> tuple[Word, ...]:
        import mlx.core as mx
        from parakeet_mlx.audio import get_logmel

        self._load()
        mel = get_logmel(mx.array(samples), self._model.preprocessor_config)
        aligned = self._model.generate(mel.astype(mx.bfloat16))[0]
        mx.clear_cache()
        most_doubt = math.log(len(self._model.vocabulary) + 1) * DOUBT_PER_ENTROPY
        return merge_tokens(
            Token(token.text, token.start, token.end, math.exp((token.confidence - 1) * most_doubt))
            for token in aligned.tokens
        )
