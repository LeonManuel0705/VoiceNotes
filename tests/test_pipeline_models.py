from __future__ import annotations

import re
import subprocess
import sys
import threading
import time
from difflib import SequenceMatcher
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest

from voicenotes.audio.decode import load_audio
from voicenotes.config import Paths
from voicenotes.live import LiveSession
from voicenotes.models import ModelStore
from voicenotes.pipeline import analyse
from voicenotes.speakers.encoder import create_encoder
from voicenotes.speech.registry import create_engine, default_engine
from voicenotes.types import SAMPLE_RATE, KnownVoice

pytestmark = [
    pytest.mark.models,
    pytest.mark.skipif(sys.platform != "darwin", reason="the test clip is made with the voices of macOS"),
]

STORE = ModelStore(Paths.resolve().models)
TEACHER, STUDENT = 0, 1
LESSON = [
    (TEACHER, "Guten Morgen zusammen. Heute sprechen wir über die Photosynthese in grünen Pflanzen."),
    (TEACHER, "Die Lichtreaktion spaltet Wasser, und dabei entsteht Sauerstoff."),
    (STUDENT, "Ich habe eine Frage. Woher kommt der Sauerstoff, aus dem Wasser oder aus der Luft?"),
    (TEACHER, "Der Sauerstoff stammt vollständig aus dem Wasser, das hat man im Labor nachgewiesen."),
    (STUDENT, "Müssen wir die Formel für die Klausur auswendig lernen?"),
    (TEACHER, "Ja, bitte schreibt sie euch auf. Größere Übungen machen wir am Donnerstag."),
]


def german_voices() -> list[str]:
    listing = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, check=True).stdout
    names = re.findall(r"^(.+?)\s+de_DE", listing, re.MULTILINE)
    others = [name for name in dict.fromkeys(names) if not name.startswith("Anna")]
    if "Anna" not in listing or not others:
        pytest.skip("two German voices are needed")
    return ["Anna", next((name for name in others if name.startswith("Reed")), others[0])]


@pytest.fixture(scope="module")
def lesson(tmp_path_factory) -> np.ndarray:
    voices = german_voices()
    folder = tmp_path_factory.mktemp("say")
    parts = [np.zeros(SAMPLE_RATE // 2, dtype=np.float32)]
    for index, (who, line) in enumerate(LESSON):
        target = folder / f"{index}.aiff"
        subprocess.run(["say", "-v", voices[who], "-o", str(target), line], check=True)
        parts += [load_audio(target), np.zeros(SAMPLE_RATE * 6 // 10, dtype=np.float32)]
    return np.concatenate(parts)


@pytest.fixture(scope="module")
def engine():
    engine = create_engine(STORE)
    yield engine
    engine.unload()


@pytest.fixture(scope="module")
def encoder():
    encoder = create_encoder(STORE)
    yield encoder
    encoder.unload()


def plain(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def agreement(heard: str, said: str) -> float:
    return SequenceMatcher(None, plain(heard), plain(said), autojunk=False).ratio()


def test_a_lesson_becomes_text_with_the_right_people(lesson, engine, encoder):
    result = analyse(lesson, engine=engine, encoder=encoder)
    assert result.language == "de"
    assert result.engine == default_engine()
    assert len(result.speakers) == 2
    for who in (TEACHER, STUDENT):
        heard = " ".join(segment.text for segment in result.segments if segment.speaker == who)
        said = " ".join(line for speaker, line in LESSON if speaker == who)
        assert agreement(heard, said) > 0.93
    words = [word for segment in result.segments for word in segment.words]
    assert all(before.start <= after.start for before, after in pairwise(words))
    assert words[-1].end <= result.duration + 0.1

    student = KnownVoice(5, "Student", result.speakers[STUDENT].embedding)
    again = analyse(lesson[: 25 * SAMPLE_RATE], engine=engine, encoder=encoder, voices=[student])
    assert [speaker.voice_id for speaker in again.speakers] == [None, 5]


class Playback:
    device = "Playback"
    replaced = False

    def __init__(self, audio: np.ndarray, speed: float) -> None:
        self.audio = audio
        self.speed = speed
        self.finished = threading.Event()

    def start(self, on_audio) -> None:
        threading.Thread(target=self._play, args=(on_audio,), daemon=True).start()

    def stop(self) -> None:
        self.finished.wait()

    def _play(self, on_audio) -> None:
        begun = time.monotonic()
        for start in range(0, self.audio.size, 1600):
            on_audio(self.audio[start : start + 1600])
            due = begun + start / SAMPLE_RATE / self.speed
            time.sleep(max(due - time.monotonic(), 0.0))
        self.finished.set()


def test_a_running_lesson_is_written_down_while_it_is_recorded(lesson, engine, encoder, tmp_path: Path):
    events: list[tuple[str, dict]] = []
    playback = Playback(lesson, speed=4.0)
    session = LiveSession(
        source=playback,
        engine=engine,
        encoder=encoder,
        target=tmp_path / "lesson.flac",
        on_event=lambda name, payload: events.append((name, payload)),
    )
    session.start()
    playback.finished.wait()
    before_stop = len(session.segments)
    started = time.monotonic()
    path = session.stop()
    assert time.monotonic() - started < 3.0
    assert before_stop >= 3
    heard = " ".join(segment["text"] for segment in session.segments)
    assert agreement(heard, " ".join(line for _, line in LESSON)) > 0.9
    assert {segment["speaker"]["position"] for segment in session.segments} == {1, 2}
    assert any(name == "recording.draft" and payload["text"] for name, payload in events)
    assert load_audio(path).size == lesson.size
