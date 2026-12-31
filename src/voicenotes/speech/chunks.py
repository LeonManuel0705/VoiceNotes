from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace

import numpy as np

from ..audio.vad import (
    FRAME,
    FRAME_SECONDS,
    SPEECH,
    Scorer,
    frames_in,
    loudness,
    quietest_frame,
    regions_from_scores,
    speech_scores,
)
from ..types import SAMPLE_RATE, Transcript, Word
from .invented import surely_spoken_language, without_invented
from .language import detect_language

LONGEST_CHUNK = 20.0
SHORTEST_INPUT = SAMPLE_RATE

SURELY_SILENT = 0.1
SKIPPED_SILENCE = 4.0
MARGIN = 0.6

SUSPICIOUS_SPEECH = 1.2
SECOND_LISTEN = 15.0
CONTEXT = 0.3
STILLNESS = np.zeros(SAMPLE_RATE // 2, dtype=np.float32)

Listen = Callable[[np.ndarray], tuple[Word, ...]]


@dataclass(frozen=True, slots=True)
class Chunk:
    first: int
    last: int


@dataclass(frozen=True, slots=True)
class Recording:
    audio: np.ndarray
    scores: np.ndarray
    levels: np.ndarray

    @classmethod
    def examine(cls, audio: np.ndarray, scorer: Scorer | None = None) -> Recording:
        return cls(audio, speech_scores(audio, scorer), loudness(audio))

    def chunk(self, first: int, last: int) -> Chunk:
        return Chunk(first * FRAME, min(last * FRAME, self.audio.size))

    def divide(self, start: int, end: int, longest: float) -> Iterator[Chunk]:
        limit = frames_in(longest)
        while end - start > limit:
            window = slice(start, start + limit)
            cut = start + quietest_frame(self.scores[window], self.levels[window], limit // 2) + 1
            yield self.chunk(start, cut)
            start = cut
        yield self.chunk(start, end)


def _stretches(scores: np.ndarray) -> Iterator[tuple[int, int]]:
    heard = np.flatnonzero(scores >= SURELY_SILENT)
    if heard.size == 0:
        return
    breaks = np.flatnonzero(np.diff(heard) > frames_in(SKIPPED_SILENCE))
    margin = frames_in(MARGIN)
    for first, last in zip(heard[np.r_[0, breaks + 1]], heard[np.r_[breaks, heard.size - 1]], strict=True):
        yield max(int(first) - margin, 0), min(int(last) + 1 + margin, scores.size)


def plan_chunks(recording: Recording) -> list[Chunk]:
    return [
        chunk
        for start, end in _stretches(recording.scores)
        for chunk in recording.divide(start, end, LONGEST_CHUNK)
    ]


def _hear(recording: Recording, chunk: Chunk, listen: Listen) -> list[Word]:
    samples = recording.audio[chunk.first : chunk.last]
    offset = chunk.first / SAMPLE_RATE
    padded = np.pad(samples, (0, max(SHORTEST_INPUT - samples.size, 0)))
    return [replace(word, start=word.start + offset, end=word.end + offset) for word in listen(padded)]


def _unheard(recording: Recording, chunk: Chunk, words: list[Word]) -> Iterator[tuple[int, int]]:
    edges = [chunk.first / SAMPLE_RATE]
    for word in words:
        edges += [word.start, word.end]
    edges.append(chunk.last / SAMPLE_RATE)
    for begin, end in zip(edges[::2], edges[1::2], strict=True):
        first, last = int(begin / FRAME_SECONDS), int(np.ceil(end / FRAME_SECONDS))
        voiced = np.flatnonzero(recording.scores[first:last] >= SPEECH)
        if voiced.size * FRAME_SECONDS >= SUSPICIOUS_SPEECH:
            yield first + int(voiced[0]), first + int(voiced[-1]) + 1


def _listen_again(recording: Recording, chunk: Chunk, words: list[Word], listen: Listen) -> list[Word]:
    found: list[Word] = []
    context = frames_in(CONTEXT)
    for first, last in _unheard(recording, chunk, words):
        begin, end = first * FRAME_SECONDS, last * FRAME_SECONDS
        around = max(first - context, 0), min(last + context, recording.scores.size)
        for part in recording.divide(*around, SECOND_LISTEN):
            found += [
                word for word in _hear(recording, part, listen) if begin <= (word.start + word.end) / 2 <= end
            ]
    return sorted([*words, *found], key=lambda word: word.start) if found else words


def listen_alone(audio: np.ndarray, start: float, end: float, listen: Listen) -> tuple[Word, ...]:
    first = max(int((start - CONTEXT) * SAMPLE_RATE), 0)
    phrase = audio[first : int((end + CONTEXT) * SAMPLE_RATE)]
    return listen(np.concatenate((STILLNESS, phrase, STILLNESS)))


def transcribe_chunks(
    audio: np.ndarray,
    listen: Listen,
    *,
    engine: str,
    language: str | None,
    progress: Callable[[float], None] | None,
    scorer: Scorer | None = None,
) -> Transcript:
    recording = Recording.examine(audio, scorer)
    words: list[Word] = []
    for chunk in plan_chunks(recording):
        words += _listen_again(recording, chunk, _hear(recording, chunk, listen), listen)
        if progress is not None:
            progress(chunk.last / audio.size)
    words = without_invented(
        words,
        lambda start, end: listen_alone(audio, start, end, listen),
        language or surely_spoken_language(words),
    )
    return Transcript(
        words=tuple(words),
        language=language or detect_language(" ".join(word.text for word in words)),
        duration=audio.size / SAMPLE_RATE,
        engine=engine,
        regions=tuple(regions_from_scores(recording.scores, audio.size / SAMPLE_RATE)),
    )
