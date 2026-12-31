from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

import numpy as np

from ..types import Analysis, KnownVoice, Progress

OnEvent = Callable[[str, dict], None]


class Preempted(Exception):
    pass


class RecordingSession(Protocol):
    @property
    def elapsed(self) -> float: ...

    @property
    def notice(self) -> dict | None: ...

    @property
    def segments(self) -> list[dict]: ...

    def start(self) -> None: ...

    def pause(self) -> None: ...

    def resume(self) -> None: ...

    def stop(self) -> Path: ...

    def discard(self) -> None: ...


class Backend(Protocol):
    demo: bool

    @property
    def encoder_name(self) -> str | None: ...

    def engine(self) -> dict: ...

    def models(self) -> list[dict]: ...

    def download(self, model_id: str, on_change: Callable[[dict], None]) -> dict: ...

    def devices(self) -> list[dict]: ...

    def require_speech(self) -> None: ...

    def require_insights(self) -> None: ...

    def open_session(
        self,
        *,
        target: Path,
        device: str | None,
        language: str | None,
        voices: Sequence[KnownVoice],
        vocabulary: Sequence[tuple[str, str]],
        drop_hesitations: bool,
        first_color: int,
        on_event: OnEvent,
    ) -> RecordingSession: ...

    def load_audio(self, path: Path) -> np.ndarray: ...

    def analyse(
        self,
        audio: np.ndarray,
        *,
        note: dict,
        language: str | None,
        voices: Sequence[KnownVoice],
        vocabulary: Sequence[tuple[str, str]],
        drop_hesitations: bool,
        progress: Progress,
    ) -> Analysis: ...

    def summarise(self, note: dict, on_progress: Callable[[float], None]) -> dict: ...

    def recording_changed(self, active: bool) -> None: ...

    def release(self) -> None: ...
