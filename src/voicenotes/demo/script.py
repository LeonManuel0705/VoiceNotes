from __future__ import annotations

import random
import re
import zlib
from collections.abc import Mapping

import numpy as np

from ..types import Analysis, DetectedSpeaker, Segment, Word
from .lessons import Lesson

ENGINE_NAME = "demo"
ENCODER_NAME = "demo-voices"
INSIGHT_MODEL = "Qwen3 4B"
VOICE_PRINT_SIZE = 64
SECONDS_PER_LETTER = 0.044
THINKING_PAUSE = (1.8, 4.5)
THINKING_CHANCE = 0.12
QUIET_WORK = "Ihr habt eine Minute."
QUIET_WORK_SECONDS = 24.0
SEGMENT_LENGTH = 110
SENTENCE = re.compile(r"(?<=[a-zäöüß][.?!]) (?=[A-ZÄÖÜ])")


def cast(lesson: Lesson) -> list[str]:
    return list(dict.fromkeys(name for name, _ in lesson.turns))


def voice_print(name: str) -> np.ndarray:
    generator = np.random.default_rng(zlib.crc32(name.encode()))
    vector = generator.normal(size=VOICE_PRINT_SIZE).astype(np.float32)
    return vector / np.linalg.norm(vector)


def perform(lesson: Lesson) -> list[Segment]:
    chance = random.Random(zlib.crc32(lesson.title.encode()))
    names = cast(lesson)
    segments: list[Segment] = []
    clock = 0.8
    for name, text in lesson.turns:
        for part in split_turn(text):
            words = speak_words(part, clock, chance)
            segments.append(
                Segment(
                    start=words[0].start,
                    end=words[-1].end,
                    text=part,
                    speaker=names.index(name),
                    words=words,
                    confidence=round(chance.uniform(0.88, 0.99), 3),
                )
            )
            clock = words[-1].end + chance.uniform(0.5, 1.1)
        clock += chance.uniform(0.1, 0.8)
        if text.endswith(QUIET_WORK):
            clock += QUIET_WORK_SECONDS
        elif chance.random() < THINKING_CHANCE:
            clock += chance.uniform(*THINKING_PAUSE)
    return segments


def split_turn(text: str) -> list[str]:
    parts: list[str] = []
    for sentence in SENTENCE.split(text):
        if parts and len(parts[-1]) + len(sentence) < SEGMENT_LENGTH:
            parts[-1] += f" {sentence}"
        else:
            parts.append(sentence)
    return parts


def speak_words(text: str, start: float, chance: random.Random) -> tuple[Word, ...]:
    words = []
    clock = start
    for text_word in text.split():
        length = 0.07 + len(text_word) * SECONDS_PER_LETTER * chance.uniform(0.85, 1.2)
        words.append(Word(round(clock, 3), round(clock + length, 3), text_word, chance.uniform(0.85, 1.0)))
        clock += length + pause_after(text_word, chance)
    return tuple(words)


def pause_after(word: str, chance: random.Random) -> float:
    if word[-1] in ".?!":
        return chance.uniform(0.45, 0.9)
    if word[-1] in ",:;":
        return chance.uniform(0.12, 0.35)
    return 0.03


def lesson_length(segments: list[Segment]) -> float:
    return round(segments[-1].end + 1.2, 3) if segments else 0.0


def analyse_lesson(lesson: Lesson, voices: Mapping[str, int], stretch: float = 1.0) -> Analysis:
    segments = [move(segment, factor=stretch) for segment in perform(lesson)]
    speakers = tuple(
        DetectedSpeaker(
            index=index,
            seconds=sum(segment.end - segment.start for segment in segments if segment.speaker == index),
            embedding=voice_print(name),
            voice_id=voices.get(name) if name in lesson.recognised else None,
            similarity=0.91 if name in lesson.recognised else 0.0,
        )
        for index, name in enumerate(cast(lesson))
    )
    duration = lesson_length(perform(lesson)) * stretch
    return Analysis(duration, lesson.language, ENGINE_NAME, tuple(segments), speakers)


def move(segment: Segment, *, factor: float = 1.0, seconds: float = 0.0) -> Segment:
    return Segment(
        start=segment.start * factor + seconds,
        end=segment.end * factor + seconds,
        text=segment.text,
        speaker=segment.speaker,
        words=tuple(
            Word(word.start * factor + seconds, word.end * factor + seconds, word.text, word.confidence)
            for word in segment.words
        ),
        confidence=segment.confidence,
    )


def insights_of(lesson: Lesson, segments: list[dict]) -> dict:
    tasks = []
    for text, quote in lesson.insights["tasks"]:
        said = next((segment for segment in segments if quote in segment["original"]), None)
        if said:
            tasks.append({"text": text, "segment_id": said["id"], "start": said["start"]})
    return {**lesson.insights, "tasks": tasks, "model": INSIGHT_MODEL}
