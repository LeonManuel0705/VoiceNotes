from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ..types import KnownVoice

RECOGNISED = 0.7
CERTAIN = 0.75


@dataclass(frozen=True, slots=True)
class Match:
    voice: KnownVoice
    similarity: float


def recognise(centres: np.ndarray, voices: Sequence[KnownVoice]) -> dict[int, Match]:
    if not voices or not len(centres):
        return {}
    known = np.stack([voice.embedding / np.linalg.norm(voice.embedding) for voice in voices])
    likeness = centres @ known.T
    matches: dict[int, Match] = {}
    taken: set[int] = set()
    for flat in np.argsort(likeness, axis=None)[::-1].tolist():
        speaker, voice = divmod(flat, len(voices))
        similarity = float(likeness[speaker, voice])
        if similarity < RECOGNISED:
            break
        if speaker in matches or (voice in taken and similarity < CERTAIN):
            continue
        matches[speaker] = Match(voices[voice], similarity)
        taken.add(voice)
    return matches
