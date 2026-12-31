from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ..types import SAMPLE_RATE, KnownVoice, Region, Turn, VoiceEncoder
from .clustering import trust
from .encoder import normalised
from .voices import recognise

PALETTE = 8
SAME_VOICE = 0.55
ENOUGH_TO_COMPARE = 0.8
ENOUGH_FOR_A_NEW_VOICE = 1.2


@dataclass(slots=True)
class LiveSpeaker:
    position: int
    color: int
    total: np.ndarray
    seconds: float = 0.0
    voice: KnownVoice | None = None

    def as_json(self) -> dict:
        return {
            "key": self.position,
            "position": self.position,
            "label": self.voice.name if self.voice else None,
            "color": self.color,
            "voice_id": self.voice.id if self.voice else None,
        }


class SpeakerTracker:
    def __init__(self, encoder: VoiceEncoder, voices: Sequence[KnownVoice], first_color: int = 0) -> None:
        self._encoder = encoder
        self._voices = voices
        self._first_color = first_color
        self._speakers: list[LiveSpeaker] = []
        self._current: LiveSpeaker | None = None

    def speaker(self, key: int) -> dict:
        return self._speakers[key - 1].as_json()

    def follow(self, audio: np.ndarray, regions: Sequence[Region]) -> list[Turn]:
        long_enough = [region for region in regions if region.seconds >= ENOUGH_TO_COMPARE]
        clips = [audio[int(r.start * SAMPLE_RATE) : int(r.end * SAMPLE_RATE)] for r in long_enough]
        vectors = dict(zip(long_enough, self._encoder.embed(clips), strict=True))
        turns = []
        for region in regions:
            if region in vectors:
                self._current = self._attribute(vectors[region], region.seconds)
            if self._current is not None:
                turns.append(Turn(region.start, region.end, self._current.position))
        return turns

    def _attribute(self, vector: np.ndarray, seconds: float) -> LiveSpeaker:
        closest, similarity = self._closest(vector, seconds)
        if closest is not None and similarity < SAME_VOICE and seconds < ENOUGH_FOR_A_NEW_VOICE:
            return closest
        if closest is None or similarity < SAME_VOICE:
            closest = LiveSpeaker(len(self._speakers) + 1, self._free_color(), np.zeros_like(vector))
            self._speakers.append(closest)
        closest.total = closest.total + vector * seconds
        closest.seconds += seconds
        self._recognise(closest)
        return closest

    def _closest(self, vector: np.ndarray, seconds: float) -> tuple[LiveSpeaker | None, float]:
        if not self._speakers:
            return None, 0.0
        known = trust(np.array([speaker.seconds for speaker in self._speakers])) * trust(np.array(seconds))
        likeness = normalised(np.stack([speaker.total for speaker in self._speakers])) @ vector / known
        return self._speakers[int(likeness.argmax())], float(likeness.max())

    def _recognise(self, speaker: LiveSpeaker) -> None:
        if speaker.voice is not None:
            return
        taken = {other.voice.id for other in self._speakers if other.voice}
        free = [voice for voice in self._voices if voice.id not in taken]
        match = recognise(normalised(speaker.total)[None], free).get(0)
        if match is not None:
            speaker.voice = match.voice
            speaker.color = match.voice.color

    def _free_color(self) -> int:
        used = {speaker.color for speaker in self._speakers}
        offered = [(self._first_color + step) % PALETTE for step in range(PALETTE)]
        return next((color for color in offered if color not in used), offered[len(self._speakers) % PALETTE])
