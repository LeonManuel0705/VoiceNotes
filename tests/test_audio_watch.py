from __future__ import annotations

import numpy as np
import pytest

from voicenotes.audio import watch
from voicenotes.audio.watch import LONGEST_RETRY, LOST_AFTER, SILENT_AFTER, MicrophoneWatch
from voicenotes.errors import MicrophoneError
from voicenotes.types import SAMPLE_RATE

BLOCK = 0.1


class Clock:
    now = 1000.0

    def monotonic(self) -> float:
        return self.now


class Desk:
    chosen = "Headset"

    def __init__(self) -> None:
        self.plugged = ["Headset", "Built-in"]
        self.device: str | None = None
        self.starts: list[str] = []
        self.on_audio = None

    @property
    def replaced(self) -> bool:
        return self.device != self.chosen

    def start(self, on_audio) -> None:
        self.starts.append(self.chosen)
        if not self.plugged:
            raise MicrophoneError("No microphone is connected.")
        self.device = self.chosen if self.chosen in self.plugged else self.plugged[0]
        self.on_audio = on_audio

    def stop(self) -> None:
        if self.on_audio is not None:
            self.on_audio(np.full(7, 0.5, dtype=np.float32))
        self.on_audio = None


class Lesson:
    def __init__(self, monkeypatch) -> None:
        self.clock = Clock()
        monkeypatch.setattr(watch, "time", self.clock)
        self.desk = Desk()
        self.waiting: list[np.ndarray] = []
        self.notices: list[tuple[str, str]] = []
        self.kept = 0
        self.watch = MicrophoneWatch(
            self.desk, self.waiting.append, lambda n: self.notices.append((n["code"], n["device"]))
        )

    def start(self) -> Lesson:
        self.watch.start()
        self.begun = self.clock.now
        return self

    def go_on(self, seconds: float, level: float = 0.1) -> None:
        for _ in range(round(seconds / BLOCK)):
            self.clock.now += BLOCK
            if self.desk.on_audio is not None and self.desk.device in self.desk.plugged:
                self.desk.on_audio(np.full(int(BLOCK * SAMPLE_RATE), level, dtype=np.float32))
            if not self.waiting:
                self.kept += self.watch.overdue().size
            while self.waiting:
                self.kept += self.watch.arrived(self.waiting.pop(0)).size

    @property
    def drift(self) -> float:
        return abs(self.kept / SAMPLE_RATE - (self.clock.now - self.begun))


@pytest.fixture
def lesson(monkeypatch):
    return Lesson(monkeypatch)


def test_the_chosen_microphone_needs_no_notice(lesson):
    lesson.start().go_on(60)
    assert lesson.notices == []
    assert lesson.watch.notice is None


def test_a_replaced_microphone_is_reported_from_the_start(lesson):
    lesson.desk.plugged = ["Built-in"]
    lesson.start()
    assert lesson.notices == [("switched", "Built-in")]
    assert lesson.watch.notice == {"code": "switched", "device": "Built-in"}


def test_a_microphone_that_vanishes_is_replaced_and_the_time_goes_on(lesson):
    lesson.start().go_on(10)
    lesson.desk.plugged = ["Built-in"]
    lesson.go_on(20)
    assert lesson.notices == [("searching", "Headset"), ("switched", "Built-in")]
    assert lesson.drift < 0.15
    assert len(lesson.desk.starts) == 2


def test_without_any_microphone_the_search_goes_on_with_growing_pauses(lesson):
    lesson.start().go_on(10)
    lesson.desk.plugged = []
    lesson.go_on(600)
    assert lesson.notices == [("searching", "Headset")]
    assert lesson.drift < LOST_AFTER
    attempts = len(lesson.desk.starts)
    assert 600 / LONGEST_RETRY - 5 < attempts < 600 / LONGEST_RETRY + 8
    lesson.desk.plugged = ["Headset"]
    lesson.go_on(LONGEST_RETRY + 1)
    assert lesson.notices[1:] == [("clear", "Headset")]
    assert lesson.watch.notice is None
    assert lesson.drift < 0.15


def test_a_microphone_that_opens_but_stays_mute_is_tried_again(lesson):
    lesson.start().go_on(1)
    lesson.desk.on_audio = None
    lesson.desk.start = lambda on_audio: lesson.desk.starts.append("mute")
    lesson.go_on(60)
    assert lesson.notices == [("searching", "Headset")]
    assert 4 <= lesson.desk.starts.count("mute") <= 9


def test_only_zeros_are_reported_until_sound_arrives(lesson):
    lesson.start().go_on(3)
    lesson.go_on(SILENT_AFTER - 0.5, level=0.0)
    assert lesson.notices == []
    lesson.go_on(60, level=0.0)
    assert lesson.notices == [("silent", "Headset")]
    lesson.go_on(1)
    assert lesson.notices[1:] == [("clear", "Headset")]
    assert lesson.drift < 0.15


def test_after_silence_the_notice_about_the_other_microphone_returns(lesson):
    lesson.desk.plugged = ["Built-in"]
    lesson.start().go_on(6, level=0.0)
    lesson.go_on(1)
    assert [code for code, _ in lesson.notices] == ["switched", "silent", "switched"]


def test_nothing_is_opened_after_the_end(lesson):
    lesson.start().go_on(1)
    lesson.desk.plugged = []
    lesson.go_on(5)
    lesson.watch.stop()
    lesson.desk.plugged = ["Headset"]
    attempts = len(lesson.desk.starts)
    lesson.go_on(60)
    assert len(lesson.desk.starts) == attempts
    assert lesson.desk.on_audio is None
