from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

import numpy as np

from ..audio.vad import FRAME, FRAME_SECONDS, loudness
from ..types import SAMPLE_RATE, DetectedSpeaker, KnownVoice, Region, Turn, VoiceEncoder
from .clustering import agglomerate, centroids, join_similar, smoothest_path
from .voices import recognise

VOICE_WINDOW = 4.0
SHORTEST_VOICE = 1.2
TURN_WINDOW = 1.5
SMALLEST_SPEAKER = 2.0
MOST_SPEAKERS = 50
SWITCH_INSIDE = 0.2
SWITCH_AT_PAUSE = 0.05
BRIDGED_PAUSE = 1.0
CLIPS_PER_STEP = 64


@dataclass(frozen=True, slots=True)
class Window:
    start: float
    end: float
    region: int

    @property
    def seconds(self) -> float:
        return self.end - self.start

    @property
    def centre(self) -> float:
        return (self.start + self.end) / 2


def separate(
    audio: np.ndarray,
    regions: Sequence[Region],
    encoder: VoiceEncoder,
    voices: Sequence[KnownVoice],
    progress: Callable[[float], None] | None = None,
) -> tuple[list[Turn], list[DetectedSpeaker]]:
    windows = cover(regions, TURN_WINDOW)
    if not windows:
        return [], []
    passages = _passages(regions)
    heard = _embed(audio, dict.fromkeys([*passages, *windows]), encoder, progress)
    vectors = np.stack([heard[window] for window in windows])
    centres = _voices(np.stack([heard[passage] for passage in passages]), _lengths(passages))
    labels, centres = _settle(vectors, windows, centres)
    matches = recognise(centres, voices)
    labels = _join_by_voice(labels, {speaker: match.voice.id for speaker, match in matches.items()})
    turns = _turns(windows, labels, _quietest_moment(audio))
    seconds = np.bincount(
        [turn.speaker for turn in turns],
        weights=[turn.end - turn.start for turn in turns],
        minlength=len(centres),
    )
    order = [int(label) for label in np.argsort(-seconds, kind="stable") if seconds[label] > 0]
    final = centroids(vectors, labels, _lengths(windows))
    speakers = [
        DetectedSpeaker(
            index=index,
            seconds=float(seconds[label]),
            embedding=final[label],
            voice_id=matches[label].voice.id if label in matches else None,
            similarity=matches[label].similarity if label in matches else 0.0,
        )
        for index, label in enumerate(order)
    ]
    position = {label: index for index, label in enumerate(order)}
    return _bridge([Turn(turn.start, turn.end, position[turn.speaker]) for turn in turns]), speakers


def cover(regions: Sequence[Region], length: float) -> list[Window]:
    windows = []
    for index, region in enumerate(regions):
        steps = round(region.seconds / length) - 1
        if steps <= 0:
            windows.append(Window(region.start, region.end, index))
            continue
        for start in np.linspace(region.start, region.end - length, steps + 1).tolist():
            windows.append(Window(start, start + length, index))
    return windows


def _passages(regions: Sequence[Region]) -> list[Window]:
    enough = min(SHORTEST_VOICE, max(region.seconds for region in regions))
    return [passage for passage in cover(regions, VOICE_WINDOW) if passage.seconds >= enough]


def _embed(
    audio: np.ndarray,
    windows: Iterable[Window],
    encoder: VoiceEncoder,
    progress: Callable[[float], None] | None,
) -> dict[Window, np.ndarray]:
    windows = list(windows)
    heard: dict[Window, np.ndarray] = {}
    for first in range(0, len(windows), CLIPS_PER_STEP):
        chosen = windows[first : first + CLIPS_PER_STEP]
        clips = [audio[int(w.start * SAMPLE_RATE) : int(w.end * SAMPLE_RATE)] for w in chosen]
        heard.update(zip(chosen, encoder.embed(clips), strict=True))
        if progress is not None:
            progress(len(heard) / len(windows))
    return heard


def _voices(vectors: np.ndarray, seconds: np.ndarray) -> np.ndarray:
    labels = agglomerate(vectors, seconds)
    longest_first = np.argsort(-np.bincount(labels, weights=seconds), kind="stable")
    return centroids(vectors, labels, seconds)[longest_first[:MOST_SPEAKERS]]


def _lengths(windows: Sequence[Window]) -> np.ndarray:
    return np.array([window.seconds for window in windows], dtype=np.float32)


def _settle(
    vectors: np.ndarray, windows: Sequence[Window], centres: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    lengths = _lengths(windows)
    while True:
        labels = _assign(vectors, windows, centres)
        seconds = np.bincount(labels, weights=lengths, minlength=len(centres))
        if len(centres) > 1 and seconds.min() < SMALLEST_SPEAKER:
            centres = np.delete(centres, int(seconds.argmin()), axis=0)
            continue
        joined = join_similar(vectors, labels, lengths)
        settled = centroids(vectors, joined, lengths)
        if len(settled) == len(centres):
            return labels, settled
        centres = settled


def _assign(vectors: np.ndarray, windows: Sequence[Window], centres: np.ndarray) -> np.ndarray:
    weight = np.minimum(_lengths(windows) / TURN_WINDOW, 1.0)
    regions = np.array([window.region for window in windows])
    switching = np.where(np.diff(regions, prepend=-1) > 0, SWITCH_AT_PAUSE, SWITCH_INSIDE)
    return smoothest_path(vectors @ centres.T * weight[:, None], switching)


def _join_by_voice(labels: np.ndarray, voice_of: dict[int, int]) -> np.ndarray:
    first_with: dict[int, int] = {}
    target = {speaker: first_with.setdefault(voice, speaker) for speaker, voice in voice_of.items()}
    return np.array([target.get(label, label) for label in labels.tolist()], dtype=np.int64)


def _turns(
    windows: Sequence[Window], labels: np.ndarray, boundary: Callable[[float, float], float]
) -> list[Turn]:
    turns: list[Turn] = []
    start = windows[0].start
    for index, window in enumerate(windows):
        last = index + 1 == len(windows)
        if last or windows[index + 1].region != window.region:
            turns.append(Turn(start, window.end, int(labels[index])))
            start = window.end if last else windows[index + 1].start
        elif labels[index + 1] != labels[index]:
            change = boundary(window.centre, windows[index + 1].centre)
            turns.append(Turn(start, change, int(labels[index])))
            start = change
    return turns


def _quietest_moment(audio: np.ndarray) -> Callable[[float, float], float]:
    def find(first: float, last: float) -> float:
        begin = int(first * SAMPLE_RATE)
        levels = loudness(audio[begin : max(int(last * SAMPLE_RATE), begin + FRAME)])
        return first + (int(levels.argmin()) + 0.5) * FRAME_SECONDS

    return find


def _bridge(turns: Sequence[Turn]) -> list[Turn]:
    joined: list[Turn] = []
    for turn in turns:
        before = joined[-1] if joined else None
        if before and before.speaker == turn.speaker and turn.start - before.end <= BRIDGED_PAUSE:
            joined[-1] = Turn(before.start, turn.end, turn.speaker)
        else:
            joined.append(turn)
    return joined
