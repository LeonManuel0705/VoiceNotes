from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files

import numpy as np

from ..onnx import onnxruntime
from ..types import SAMPLE_RATE, Region

FRAME = 512
FRAME_SECONDS = FRAME / SAMPLE_RATE
CONTEXT = 64
BLOCK_FRAMES = 512
STATE_SHAPE = (1, 1, 128)

SPEECH = 0.5
STILL_SPEECH = 0.35

SHORTEST_SPEECH = 0.2
SHORTEST_SILENCE = 0.25
PADDING = 0.1

TARGET_LEVEL = -20.0
MOST_GAIN = 35.0
FORGET_PER_SECOND = 2.0

PREROLL = 0.4
TAIL = 0.3
NATURAL_PAUSE = 0.5
RELAXED_PAUSE = 0.2
RELAX_AFTER = 8.0
LONGEST_UTTERANCE = 20.0
SHORTEST_VOICED = 0.1
CUT_SPAN = 5

Scorer = Callable[[np.ndarray], np.ndarray]


def frames_in(seconds: float) -> int:
    return round(seconds / FRAME_SECONDS)


@lru_cache(maxsize=1)
def _session() -> onnxruntime.InferenceSession:
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    model = files("voicenotes.audio").joinpath("silero", "silero_vad_16k.onnx").read_bytes()
    return onnxruntime.InferenceSession(model, options, providers=["CPUExecutionProvider"])


def loudness(samples: np.ndarray) -> np.ndarray:
    frames = _whole_frames(samples).reshape(-1, FRAME)
    power = np.einsum("ij,ij->i", frames, frames) / FRAME
    return 10 * np.log10(power + 1e-10)


class SileroScorer:
    def __init__(self) -> None:
        self._reference = TARGET_LEVEL
        self._context = np.zeros(CONTEXT, dtype=np.float32)
        self._hidden = np.zeros(STATE_SHAPE, dtype=np.float32)
        self._cell = np.zeros(STATE_SHAPE, dtype=np.float32)

    def __call__(self, samples: np.ndarray) -> np.ndarray:
        frames = samples.reshape(-1, FRAME) * self._gains(samples)[:, None]
        scores = [self._score(frames[at : at + BLOCK_FRAMES]) for at in range(0, len(frames), BLOCK_FRAMES)]
        return np.concatenate(scores) if scores else np.empty(0, dtype=np.float32)

    def _gains(self, samples: np.ndarray) -> np.ndarray:
        references = []
        for level in loudness(samples).tolist():
            self._reference = max(level, self._reference - FORGET_PER_SECOND * FRAME_SECONDS)
            references.append(self._reference)
        decibels = np.clip(TARGET_LEVEL - np.array(references, dtype=np.float32), 0.0, MOST_GAIN)
        return 10 ** (decibels / 20)

    def _score(self, frames: np.ndarray) -> np.ndarray:
        block = np.empty((len(frames), CONTEXT + FRAME), dtype=np.float32)
        block[0, :CONTEXT] = self._context
        block[1:, :CONTEXT] = frames[:-1, -CONTEXT:]
        block[:, CONTEXT:] = frames
        self._context = frames[-1, -CONTEXT:].copy()
        scores, self._hidden, self._cell = _session().run(
            ["speech_probs", "hn", "cn"], {"input": block, "h": self._hidden, "c": self._cell}
        )
        return scores.reshape(-1)


def _whole_frames(audio: np.ndarray) -> np.ndarray:
    missing = -audio.size % FRAME
    return np.pad(audio, (0, missing)) if missing else audio


def speech_scores(audio: np.ndarray, scorer: Scorer | None = None) -> np.ndarray:
    return (scorer or SileroScorer())(_whole_frames(audio))


def _voiced_runs(scores: np.ndarray) -> Iterator[tuple[int, int]]:
    start: int | None = None
    last = 0
    allowed_gap = frames_in(SHORTEST_SILENCE)
    for index in np.flatnonzero(scores >= STILL_SPEECH).tolist():
        if start is not None and index - last > allowed_gap:
            yield start, last + 1
            start = None
        if start is None and scores[index] >= SPEECH:
            start = index
        last = index
    if start is not None:
        yield start, last + 1


def regions_from_scores(scores: np.ndarray, duration: float) -> list[Region]:
    runs = [
        (first, last) for first, last in _voiced_runs(scores) if last - first >= frames_in(SHORTEST_SPEECH)
    ]
    if not runs:
        return []
    starts, ends = np.array(runs, dtype=np.float64).T * FRAME_SECONDS
    ends = np.minimum(ends, duration)
    half_gaps = (starts[1:] - ends[:-1]) / 2
    lead = np.minimum(np.concatenate((starts[:1], half_gaps)), PADDING)
    trail = np.minimum(np.concatenate((half_gaps, duration - ends[-1:])), PADDING)
    return [Region(float(start), float(end)) for start, end in zip(starts - lead, ends + trail, strict=True)]


def find_speech(audio: np.ndarray, scorer: Scorer | None = None) -> list[Region]:
    return regions_from_scores(speech_scores(audio, scorer), audio.size / SAMPLE_RATE)


def _smooth(values: np.ndarray, span: int) -> np.ndarray:
    padded = np.pad(values, (span // 2, span - 1 - span // 2), mode="edge")
    return np.convolve(padded, np.full(span, 1 / span), mode="valid")


def quietest_frame(scores: np.ndarray, levels: np.ndarray, first: int) -> int:
    spoken = _smooth(scores[first:], CUT_SPAN)
    loud = _smooth(levels[first:], CUT_SPAN)
    spread = max(float(np.ptp(loud)), 1.0)
    return first + int(np.argmin(spoken + (loud - loud.min()) / spread))


@dataclass(frozen=True, slots=True)
class Utterance:
    start: float
    audio: np.ndarray

    @property
    def seconds(self) -> float:
        return self.audio.size / SAMPLE_RATE

    @property
    def end(self) -> float:
        return self.start + self.seconds


class UtteranceSplitter:
    def __init__(self, scorer: Scorer | None = None, longest: float = LONGEST_UTTERANCE) -> None:
        self._scorer = scorer or SileroScorer()
        self._longest = frames_in(longest)
        self._audio = np.empty(frames_in(2 * longest) * FRAME, dtype=np.float32)
        self._scores = np.empty(frames_in(2 * longest), dtype=np.float32)
        self._levels = np.empty(frames_in(2 * longest), dtype=np.float32)
        self._frames = 0
        self._first_sample = 0
        self._onset: int | None = None
        self._last_voiced = 0
        self._partial = np.empty(0, dtype=np.float32)

    @property
    def speaking(self) -> bool:
        return self._onset is not None and self._frames - self._last_voiced <= frames_in(TAIL)

    @property
    def running_seconds(self) -> float:
        return self._frames * FRAME_SECONDS if self._worth_hearing(self._frames) else 0.0

    @property
    def running(self) -> Utterance | None:
        return self._take(self._frames) if self._worth_hearing(self._frames) else None

    def push(self, samples: np.ndarray) -> list[Utterance]:
        pending = np.concatenate((self._partial, samples))
        whole = pending.size // FRAME * FRAME
        self._partial = pending[whole:]
        finished = []
        for at in range(0, whole, frames_in(1.0) * FRAME):
            finished += self._advance(pending[at : min(at + frames_in(1.0) * FRAME, whole)])
        return finished

    def flush(self) -> list[Utterance]:
        missing = -self._partial.size % FRAME
        finished = self.push(np.zeros(missing, dtype=np.float32))
        if self._onset is not None:
            finished += self._close(self._frames)
        self._drop(self._frames)
        self._first_sample -= missing
        if finished and missing and finished[-1].end * SAMPLE_RATE > self._first_sample + 0.5:
            finished[-1] = Utterance(finished[-1].start, finished[-1].audio[:-missing])
        return finished

    def _advance(self, samples: np.ndarray) -> list[Utterance]:
        scores = self._scorer(samples)
        levels = loudness(samples)
        finished = []
        for index, score in enumerate(scores.tolist()):
            at = self._frames
            self._audio[at * FRAME : (at + 1) * FRAME] = samples[index * FRAME : (index + 1) * FRAME]
            self._scores[at] = score
            self._levels[at] = levels[index]
            self._frames += 1
            finished += self._decide(score)
        return finished

    def _decide(self, score: float) -> list[Utterance]:
        if self._onset is None:
            if score < SPEECH:
                self._drop(max(self._frames - frames_in(PREROLL), 0))
                return []
            self._onset = self._frames - 1
        if score >= STILL_SPEECH:
            self._last_voiced = self._frames
        silent = self._frames - self._last_voiced
        if silent >= self._needed_pause():
            return self._close(self._last_voiced + min(silent, frames_in(TAIL)))
        if self._frames >= self._longest:
            return self._cut()
        return []

    def _needed_pause(self) -> int:
        length = self._frames * FRAME_SECONDS
        longest = self._longest * FRAME_SECONDS
        relax_after = min(RELAX_AFTER, longest / 2)
        return frames_in(float(np.interp(length, (relax_after, longest), (NATURAL_PAUSE, RELAXED_PAUSE))))

    def _close(self, end: int) -> list[Utterance]:
        finished = [self._take(end)] if self._worth_hearing(end) else []
        self._drop(end)
        self._onset = None
        return finished

    def _worth_hearing(self, end: int) -> bool:
        voiced = np.count_nonzero(self._scores[:end] >= STILL_SPEECH)
        return self._onset is not None and voiced >= frames_in(SHORTEST_VOICED)

    def _cut(self) -> list[Utterance]:
        end = (
            quietest_frame(self._scores[: self._frames], self._levels[: self._frames], self._longest // 2) + 1
        )
        utterance = self._take(end)
        self._drop(end)
        self._onset = 0
        return [utterance]

    def _take(self, end: int) -> Utterance:
        return Utterance(self._first_sample / SAMPLE_RATE, self._audio[: end * FRAME].copy())

    def _drop(self, count: int) -> None:
        if count == 0:
            return
        rest = self._frames - count
        self._audio[: rest * FRAME] = self._audio[count * FRAME : self._frames * FRAME].copy()
        self._scores[:rest] = self._scores[count : self._frames].copy()
        self._levels[:rest] = self._levels[count : self._frames].copy()
        self._frames = rest
        self._first_sample += count * FRAME
        self._last_voiced = max(self._last_voiced - count, 0)
