from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from scipy.signal import butter, sosfilt

from ..types import SAMPLE_RATE, Segment

VOLUME = 0.2
ROOM = 0.0008
LOOP_SECONDS = 7
NEAR_VOICE = 1.0
FAR_VOICES = (0.5, 0.36, 0.28, 0.42)
SENTENCE_ENDS = ".?!"


def murmur(segments: Sequence[Segment], duration: float, seed: int = 0) -> np.ndarray:
    generator = np.random.default_rng(seed)
    audio = generator.normal(0, ROOM, int(duration * SAMPLE_RATE)).astype(np.float32)
    loops = {}
    for place, speaker in enumerate(by_talk_time(segments)):
        distance = NEAR_VOICE if place == 0 else FAR_VOICES[(place - 1) % len(FAR_VOICES)]
        loops[speaker] = voice_loop(place, generator) * distance
    for segment in segments:
        loop = loops[segment.speaker or 0]
        effort = generator.uniform(0.6, 1.0)
        breath = 1.0
        for word in segment.words:
            first, last = int(word.start * SAMPLE_RATE), min(int(word.end * SAMPLE_RATE), len(audio))
            if last <= first:
                continue
            offset = first % (len(loop) // 2)
            length = min(last - first, len(loop) - offset)
            volume = effort * breath * generator.uniform(0.35, 1.0)
            audio[first : first + length] += (
                loop[offset : offset + length] * syllables(length, len(word.text), generator) * volume
            )
            breath = 1.0 if word.text[-1] in SENTENCE_ENDS else max(0.45, breath * 0.94)
    return audio


def by_talk_time(segments: Sequence[Segment]) -> list[int]:
    seconds: dict[int, float] = {}
    for segment in segments:
        speaker = segment.speaker or 0
        seconds[speaker] = seconds.get(speaker, 0.0) + segment.end - segment.start
    return sorted(seconds, key=lambda speaker: -seconds[speaker])


def voice_loop(place: int, generator: np.random.Generator) -> np.ndarray:
    pitch = (205, 120, 180, 135, 225)[place % 5]
    time = np.arange(LOOP_SECONDS * SAMPLE_RATE) / SAMPLE_RATE
    glide = pitch * (1 + 0.04 * np.sin(2 * np.pi * 0.6 * time + place))
    phase = 2 * np.pi * np.cumsum(glide) / SAMPLE_RATE
    hum = sum(np.sin(phase * overtone) / overtone for overtone in range(1, 9))
    band = butter(2, (250, 2800), btype="band", fs=SAMPLE_RATE, output="sos")
    voice = sosfilt(band, hum * 0.7 + generator.normal(0, 0.6, len(time)))
    return (voice / np.max(np.abs(voice)) * VOLUME).astype(np.float32)


def syllables(length: int, letters: int, generator: np.random.Generator) -> np.ndarray:
    beats = max(1, round(letters / 3))
    position = np.linspace(0, 1, length, dtype=np.float32)
    stress = generator.uniform(0.35, 1.0, beats + 2)
    contour = np.interp(position, np.linspace(0, 1, beats + 2), stress).astype(np.float32)
    swell = 0.1 + 0.9 * np.abs(np.sin(np.pi * beats * position))
    return swell * contour * np.minimum(1, np.minimum(position, 1 - position) * 8)
