from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from ..models import PARAKEET_MLX, PARAKEET_ONNX, WHISPER, ModelSpec, ModelStore, is_apple_silicon
from ..types import SpeechEngine
from .parakeet_mlx import ParakeetMlx
from .parakeet_onnx import ParakeetOnnx
from .whisper import Whisper

ENGINES: dict[str, tuple[ModelSpec, Callable[[Path], SpeechEngine]]] = {
    ParakeetMlx.name: (PARAKEET_MLX, ParakeetMlx),
    ParakeetOnnx.name: (PARAKEET_ONNX, ParakeetOnnx),
    Whisper.name: (WHISPER, Whisper),
}


def default_engine() -> str:
    return ParakeetMlx.name if is_apple_silicon() else ParakeetOnnx.name


def create_engine(store: ModelStore, name: str | None = None) -> SpeechEngine:
    chosen = name or default_engine()
    if chosen not in ENGINES:
        raise ValueError(f"Unknown speech engine {chosen}. Available: {', '.join(ENGINES)}.")
    spec, build = ENGINES[chosen]
    return build(store.path(spec))
