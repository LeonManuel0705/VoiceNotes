from __future__ import annotations

import gc
from pathlib import Path
from typing import Any

from ..models import ModelStore, catalogue
from ..types import LanguageModel
from .errors import InsightsError, InsightsUnavailable

REPETITION_PENALTY = 1.05
REPETITION_WINDOW = 100


class MlxLanguageModel:
    def __init__(self, name: str, folder: Path) -> None:
        self.name = name
        self._folder = folder
        self._model: Any = None
        self._tokenizer: Any = None

    def load(self) -> None:
        if self._model is not None:
            return
        try:
            from mlx_lm import load
        except ImportError as error:
            raise InsightsUnavailable(
                'Summaries need an extra: pip install "voicenotes[insights]".'
            ) from error
        self._model, self._tokenizer = load(str(self._folder))

    def generate(self, system: str, user: str, max_tokens: int) -> str:
        if self._model is None:
            raise InsightsError("The language model is not loaded.")
        from mlx_lm import generate
        from mlx_lm.sample_utils import make_logits_processors

        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        prompt = self._tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, enable_thinking=False
        )
        return generate(
            self._model,
            self._tokenizer,
            prompt=prompt,
            max_tokens=max_tokens,
            logits_processors=make_logits_processors(
                repetition_penalty=REPETITION_PENALTY, repetition_context_size=REPETITION_WINDOW
            ),
        )

    def unload(self) -> None:
        if self._model is None:
            return
        import mlx.core

        self._model = self._tokenizer = None
        gc.collect()
        mlx.core.clear_cache()


def create_language_model(store: ModelStore) -> LanguageModel:
    spec = next((spec for spec in catalogue() if spec.role == "insights"), None)
    if spec is None:
        raise InsightsUnavailable(
            'Summaries need a Mac with Apple silicon and an extra: pip install "voicenotes[insights]".'
        )
    return MlxLanguageModel(spec.label, store.path(spec))
