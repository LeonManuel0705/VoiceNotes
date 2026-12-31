from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

import numpy as np

SAMPLE_RATE = 16_000

Progress = Callable[[str, float], None]


@dataclass(frozen=True, slots=True)
class Word:
    start: float
    end: float
    text: str
    confidence: float = 1.0


@dataclass(frozen=True, slots=True)
class Region:
    start: float
    end: float

    @property
    def seconds(self) -> float:
        return self.end - self.start


@dataclass(frozen=True, slots=True)
class Turn:
    start: float
    end: float
    speaker: int


@dataclass(frozen=True, slots=True)
class Transcript:
    words: tuple[Word, ...]
    language: str | None
    duration: float
    engine: str
    regions: tuple[Region, ...] = ()

    @property
    def text(self) -> str:
        return " ".join(word.text for word in self.words)


@dataclass(frozen=True, slots=True)
class Segment:
    start: float
    end: float
    text: str
    speaker: int | None = None
    words: tuple[Word, ...] = ()
    confidence: float = 1.0


@dataclass(frozen=True, slots=True)
class DetectedSpeaker:
    index: int
    seconds: float
    embedding: np.ndarray
    voice_id: int | None = None
    similarity: float = 0.0


@dataclass(frozen=True, slots=True)
class Analysis:
    duration: float
    language: str | None
    engine: str
    segments: tuple[Segment, ...]
    speakers: tuple[DetectedSpeaker, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class KnownVoice:
    id: int
    name: str
    embedding: np.ndarray
    color: int = 0


class SpeechEngine(Protocol):
    name: str
    label: str

    def load(self) -> None: ...

    def transcribe(
        self, audio: np.ndarray, language: str | None = None, progress: Callable[[float], None] | None = None
    ) -> Transcript: ...

    def unload(self) -> None: ...


class VoiceEncoder(Protocol):
    name: str
    dimension: int

    def load(self) -> None: ...

    def embed(self, clips: Sequence[np.ndarray]) -> np.ndarray: ...

    def unload(self) -> None: ...


class LanguageModel(Protocol):
    name: str

    def load(self) -> None: ...

    def generate(self, system: str, user: str, max_tokens: int) -> str: ...

    def unload(self) -> None: ...
