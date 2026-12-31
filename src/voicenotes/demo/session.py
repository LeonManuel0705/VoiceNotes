from __future__ import annotations

import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

import numpy as np

from ..audio.files import RecordingWriter
from ..services.backend import OnEvent
from ..store.transcript import PALETTE_SIZE
from ..types import SAMPLE_RATE, KnownVoice, Segment
from .lessons import LIVE
from .script import cast, lesson_length, move, perform
from .sound import murmur

TICK_SECONDS = 0.1
DRAFT_TICKS = 3
LOUDEST = 0.045
TROUBLE_SECONDS = 15.0

Trouble = Literal["silent", "switched", "searching"]


class DemoSession:
    def __init__(
        self,
        *,
        target: Path,
        voices: Sequence[KnownVoice],
        first_color: int,
        on_event: OnEvent,
        device: str,
        trouble: Trouble | None = None,
        pace: float = 1.0,
    ) -> None:
        self._tick = TICK_SECONDS * pace
        self._target = target
        self._on_event = on_event
        self._script = perform(LIVE)
        self._length = lesson_length(self._script)
        self._speakers = introduce(voices, first_color)
        self._audio = murmur(self._script, self._length, seed=5)
        self._writer = RecordingWriter(target)
        self._samples = 0
        self._missed = 0
        self._device = device
        self._trouble = trouble
        self._trouble_ends = 0.0
        self._notice: dict | None = None
        self._segments: list[dict] = []
        self._running = threading.Event()
        self._ended = threading.Event()
        self._thread = threading.Thread(target=self._play, name="voicenotes-demo", daemon=True)

    @property
    def elapsed(self) -> float:
        return self._samples / SAMPLE_RATE

    @property
    def notice(self) -> dict | None:
        return self._notice

    @property
    def segments(self) -> list[dict]:
        return list(self._segments)

    def start(self) -> None:
        self._running.set()
        self._thread.start()

    def pause(self) -> None:
        self._running.clear()

    def resume(self) -> None:
        self._running.set()

    def stop(self) -> Path:
        self._ended.set()
        self._running.set()
        self._thread.join()
        self._writer.close()
        return self._target

    def discard(self) -> None:
        self.stop().unlink(missing_ok=True)

    def _play(self) -> None:
        upcoming = 0
        tick = 0
        shown = ""
        due = time.monotonic()
        while not self._ended.is_set():
            if not self._running.is_set():
                self._running.wait()
                due = time.monotonic()
                continue
            due += self._tick
            self._ended.wait(max(0.0, due - time.monotonic()))
            if self._notice and self.elapsed >= self._trouble_ends:
                self._report("clear")
            block = self._next_block()
            segment = self._segment(upcoming)
            speaking = segment.start <= self.elapsed <= segment.end
            level = min(1.0, float(np.sqrt(np.mean(np.square(block)))) / LOUDEST)
            self._on_event(
                "recording.level",
                {"level": round(level, 3), "elapsed": round(self.elapsed, 2), "speech": speaking},
            )
            tick += 1
            if self.elapsed > segment.end + 0.25:
                payload = self._payload(upcoming, segment)
                self._segments.append(payload)
                self._on_event("recording.segment", payload)
                self._on_event("recording.draft", {"start": round(segment.end, 3), "text": ""})
                upcoming += 1
                if self._trouble:
                    self._trouble_ends = self.elapsed + TROUBLE_SECONDS
                    self._report(self._trouble)
                    self._trouble = None
            elif tick % DRAFT_TICKS == 0 and self.elapsed > segment.start:
                heard = " ".join(word.text for word in segment.words if word.end <= self.elapsed)
                if heard and heard != shown:
                    self._on_event("recording.draft", {"start": round(segment.start, 3), "text": heard})
                    shown = heard

    def _report(self, code: str) -> None:
        payload = {"code": code, "device": self._device}
        self._notice = payload if code != "clear" else None
        self._on_event("recording.notice", payload)

    def _next_block(self) -> np.ndarray:
        size = int(TICK_SECONDS * SAMPLE_RATE)
        if self._notice and self._notice["code"] != "switched":
            block = np.zeros(size, dtype=np.float32)
            self._missed += size
        else:
            heard = self._samples - self._missed
            block = np.take(self._audio, range(heard, heard + size), mode="wrap")
        self._writer.write(block)
        self._samples += size
        return block

    def _segment(self, index: int) -> Segment:
        rounds, place = divmod(index, len(self._script))
        return move(self._script[place], seconds=rounds * self._length + self._missed / SAMPLE_RATE)

    def _payload(self, key: int, segment: Segment) -> dict:
        return {
            "key": key,
            "start": round(segment.start, 3),
            "end": round(segment.end, 3),
            "text": segment.text,
            "speaker": self._speakers[segment.speaker or 0],
        }


def introduce(voices: Sequence[KnownVoice], first_color: int) -> list[dict]:
    known = {voice.name: voice for voice in voices}
    names = cast(LIVE)
    taken = {known[name].color for name in names if name in known}
    palette = [(first_color + step) % PALETTE_SIZE for step in range(PALETTE_SIZE)]
    free = [color for color in palette if color not in taken]
    speakers = []
    for index, name in enumerate(names):
        voice = known.get(name)
        speakers.append(
            {
                "key": index,
                "position": index + 1,
                "label": voice.name if voice else None,
                "color": voice.color if voice else free.pop(0),
                "voice_id": voice.id if voice else None,
            }
        )
    return speakers
