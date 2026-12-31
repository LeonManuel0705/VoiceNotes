from __future__ import annotations

import os
import threading
import time
import webbrowser
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

import numpy as np
import pytest

from voicenotes.audio.decode import load_audio
from voicenotes.audio.files import RecordingWriter
from voicenotes.config import Paths
from voicenotes.services import Services
from voicenotes.store import Library
from voicenotes.types import SAMPLE_RATE, Analysis, DetectedSpeaker, Segment, Word
from voicenotes.web.app import create_app

ORIGIN = "http://localhost:5252"


SPOKEN_LANGUAGES = "bg cs da de el en es et fi fr hr hu it lt lv mt nl pl pt ro ru sk sl sv uk"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if os.environ.get("VOICENOTES_MODEL_TESTS") == "1":
        return
    for item in items:
        if "models" in item.keywords:
            item.add_marker(pytest.mark.skip(reason="needs VOICENOTES_MODEL_TESTS=1"))


@pytest.fixture(autouse=True)
def quiet_computer(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("Tests must not open a browser or an audio stream.")

    for name in ("open", "open_new", "open_new_tab"):
        monkeypatch.setattr(webbrowser, name, refuse)
    monkeypatch.setenv("VOICENOTES_HOME", str(tmp_path / "home"))
    try:
        import sounddevice
    except Exception:
        return
    for name in ("InputStream", "OutputStream", "Stream", "RawInputStream", "RawOutputStream", "RawStream"):
        monkeypatch.setattr(sounddevice, name, refuse)
    for name in ("play", "rec", "playrec"):
        monkeypatch.setattr(sounddevice, name, refuse)


def unit(*values: float) -> np.ndarray:
    vector = np.array(values, dtype=np.float32)
    return vector / np.linalg.norm(vector)


def spoken(start: float, end: float, text: str, speaker: int | None = 0) -> Segment:
    texts = text.split()
    width = (end - start) / len(texts)
    words = tuple(
        Word(start + place * width, start + (place + 1) * width, word) for place, word in enumerate(texts)
    )
    return Segment(start=start, end=end, text=text, speaker=speaker, words=words, confidence=0.9)


def analysis_of(
    *segments: Segment,
    duration: float = 30.0,
    language: str = "de",
    voices: dict[int, int] | None = None,
    embeddings: dict[int, np.ndarray] | None = None,
) -> Analysis:
    prints = {0: unit(1, 0, 0), 1: unit(0, 1, 0), 2: unit(0, 0, 1)} | (embeddings or {})
    indices = sorted({segment.speaker for segment in segments if segment.speaker is not None})
    speakers = tuple(
        DetectedSpeaker(
            index=index,
            seconds=sum(segment.end - segment.start for segment in segments if segment.speaker == index),
            embedding=prints.get(index, unit(1, 1, index)),
            voice_id=(voices or {}).get(index),
        )
        for index in indices
    )
    return Analysis(duration, language, "fake", segments, speakers)


LESSON = analysis_of(
    spoken(0.0, 4.0, "Heute geht es um die Fotosynthese in grünen Blättern."),
    spoken(5.0, 7.0, "Brauchen Pflanzen dafür Licht?", 1),
    spoken(8.0, 12.0, "Ja, ohne Licht entsteht kein Sauerstoff."),
)


class FakeSession:
    def __init__(self, target: Path, on_event: Callable[[str, dict], None]) -> None:
        self.target = target
        self.on_event = on_event
        self.elapsed = 0.0
        self.calls: list[str] = []
        self.said: dict[int, dict] = {}
        self.last_words: tuple | None = None
        self.notice: dict | None = None
        self.writer = RecordingWriter(target)

    def start(self) -> None:
        self.calls.append("start")

    def hear(self, seconds: float) -> None:
        self.writer.write(np.full(int(seconds * SAMPLE_RATE), 0.1, dtype=np.float32))
        self.elapsed += seconds

    def say(self, key: int, start: float, end: float, text: str, speaker: dict | None = None) -> None:
        payload = {"key": key, "start": start, "end": end, "text": text, "speaker": speaker}
        self.said[key] = payload
        self.on_event("recording.segment", payload)

    def warn(self, code: str, device: str) -> None:
        payload = {"code": code, "device": device}
        self.notice = payload if code != "clear" else None
        self.on_event("recording.notice", payload)

    @property
    def segments(self) -> list[dict]:
        return list(self.said.values())

    def pause(self) -> None:
        self.calls.append("pause")

    def resume(self) -> None:
        self.calls.append("resume")

    def stop(self) -> Path:
        self.calls.append("stop")
        if self.last_words:
            self.say(*self.last_words)
        self.writer.close()
        return self.target

    def discard(self) -> None:
        self.calls.append("discard")
        self.writer.close()
        self.target.unlink()


class FakeBackend:
    demo = False
    encoder_name = "fake-voices"

    def __init__(self) -> None:
        self.analysis = LESSON
        self.error: Exception | None = None
        self.missing: Exception | None = None
        self.start_error: Exception | None = None
        self.gate = threading.Event()
        self.gate.set()
        self.sessions: list[FakeSession] = []
        self.devices_asked: list[object] = []
        self.analysed: list[dict] = []
        self.running = 0
        self.most_running = 0
        self.released = 0
        self.recording = False
        self.summary_error: Exception | None = None

    def engine(self) -> dict:
        return {"name": "fake", "label": "Fake"}

    def models(self) -> list[dict]:
        return []

    def download(self, model_id: str, on_change: Callable[[dict], None]) -> dict:
        model = {"id": model_id, "state": "downloading"}
        on_change(model)
        return model

    def devices(self) -> list[dict]:
        return [{"name": "Fake", "default": True}]

    def require_speech(self) -> None:
        if self.missing:
            raise self.missing

    def require_insights(self) -> None:
        return None

    def open_session(
        self, *, target: Path, on_event: Callable[[str, dict], None], **options: object
    ) -> FakeSession:
        session = FakeSession(target, on_event)
        self.devices_asked.append(options["device"])
        if self.start_error:
            session.writer.close()
            raise self.start_error
        self.sessions.append(session)
        return session

    def load_audio(self, path: Path) -> np.ndarray:
        return load_audio(path)

    def analyse(self, audio: np.ndarray, **options: object) -> Analysis:
        self.running += 1
        self.most_running = max(self.most_running, self.running)
        try:
            self.analysed.append(options)
            options["progress"]("listen", 0.5)
            assert self.gate.wait(5)
            if self.error:
                raise self.error
            return self.analysis
        finally:
            self.running -= 1

    def summarise(self, note: dict, on_progress: Callable[[float], None]) -> dict:
        on_progress(0.5)
        if self.summary_error:
            error, self.summary_error = self.summary_error, None
            raise error
        return {"summary": "Kurz.", "key_points": ["Licht"], "tasks": [], "topics": ["Bio"], "model": "fake"}

    def recording_changed(self, active: bool) -> None:
        self.recording = active

    def release(self) -> None:
        self.released += 1


def write_tone(path: Path, seconds: float = 1.0) -> Path:
    writer = RecordingWriter(path)
    writer.write(np.full(int(seconds * SAMPLE_RATE), 0.1, dtype=np.float32))
    writer.close()
    return path


def wait_for(condition: Callable[[], object], timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "This took too long."
        time.sleep(0.005)


@pytest.fixture
def paths(tmp_path: Path) -> Paths:
    return Paths(tmp_path / "home").ensure()


@pytest.fixture
def library(paths: Paths) -> Iterator[Library]:
    library = Library(paths.database)
    yield library
    library.close()


@pytest.fixture
def backend() -> FakeBackend:
    return FakeBackend()


@pytest.fixture
def services(paths: Paths, backend: FakeBackend) -> Iterator[Services]:
    services = Services(paths, backend)
    services.start()
    yield services
    backend.gate.set()
    services.close()


class Browser:
    def __init__(self, services: Services) -> None:
        self.client = create_app(services, key=None).test_client()

    def send(self, method: str, path: str, *, headers: dict | None = None, **options: object):
        given = {"Origin": ORIGIN, "Sec-Fetch-Site": "same-origin"} if headers is None else headers
        return self.client.open(path, method=method, base_url=ORIGIN, headers=given, **options)

    def get(self, path: str, **options: object):
        return self.send("GET", path, **options)

    def post(self, path: str, body: object = None, **options: object):
        return self.send("POST", path, **({"json": body} if body is not None else {}), **options)

    def patch(self, path: str, body: object, **options: object):
        return self.send("PATCH", path, json=body, **options)

    def delete(self, path: str, **options: object):
        return self.send("DELETE", path, **options)


@pytest.fixture
def browser(services: Services) -> Browser:
    return Browser(services)


def add_note(
    services: Services, analysis: Analysis = LESSON, title: str = "Biologie", audio: bool = True
) -> int:
    name = f"{title}.flac"
    if audio:
        write_tone(services.paths.recordings / name)
    note = services.library.create_note(
        title=title, source="file", status="processing", audio_file=name if audio else None
    )
    services.library.save_analysis(
        note["id"], analysis, encoder=services.backend.encoder_name, levels=[0.5] * 72
    )
    return note["id"]


def names(items: Sequence[dict], key: str = "title") -> list[str]:
    return [item[key] for item in items]
