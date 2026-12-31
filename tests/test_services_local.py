from __future__ import annotations

import threading
from collections.abc import Callable, Iterator, Sequence

import numpy as np
import pytest
from conftest import add_note, wait_for

from voicenotes.audio import vad
from voicenotes.config import Paths
from voicenotes.models import ModelMissing, ModelStore, catalogue
from voicenotes.services import Services, local
from voicenotes.services.local import LocalBackend
from voicenotes.store import Conflict
from voicenotes.types import SAMPLE_RATE, Transcript, Word


class Memory:
    def __init__(self) -> None:
        self.loaded: set[str] = set()
        self.together: set[frozenset[str]] = set()

    def load(self, name: str) -> None:
        self.loaded.add(name)
        self.together.add(frozenset(self.loaded))

    def unload(self, name: str) -> None:
        self.loaded.discard(name)


class Engine:
    name = "fake"
    label = "Fake"

    def __init__(self, memory: Memory) -> None:
        self.memory = memory

    def load(self) -> None:
        self.memory.load("speech")

    def transcribe(
        self, audio: np.ndarray, language: str | None = None, progress: Callable[[float], None] | None = None
    ) -> Transcript:
        self.load()
        if progress:
            progress(1.0)
        words = (Word(0.0, 0.4, "Guten"), Word(0.5, 0.9, "Morgen."))
        return Transcript(words, language or "de", audio.size / SAMPLE_RATE, self.name)

    def unload(self) -> None:
        self.memory.unload("speech")


class Encoder:
    name = "redimnet2-b3"
    dimension = 3

    def load(self) -> None:
        return None

    def embed(self, clips: Sequence[np.ndarray]) -> np.ndarray:
        return np.tile(np.array([1.0, 0.0, 0.0], dtype=np.float32), (len(clips), 1))

    def unload(self) -> None:
        return None


class Model:
    name = "Fake LLM"

    def __init__(self, memory: Memory) -> None:
        self.memory = memory
        self.asked = 0
        self.gate = threading.Event()
        self.gate.set()

    def load(self) -> None:
        self.memory.load("insights")

    def generate(self, system: str, user: str, max_tokens: int) -> str:
        self.asked += 1
        assert self.gate.wait(5)
        return "{}"

    def unload(self) -> None:
        self.memory.unload("insights")


class Source:
    def __init__(self, name: str | None = None) -> None:
        self.replaced = name == "Unplugged"
        self.device = "Built-in" if self.replaced else name

    def start(self, on_audio: Callable[[np.ndarray], None]) -> None:
        for _ in range(20):
            on_audio(np.full(SAMPLE_RATE // 10, 0.1, dtype=np.float32))

    def stop(self) -> None:
        return None


@pytest.fixture
def memory() -> Memory:
    return Memory()


@pytest.fixture
def model(memory: Memory) -> Model:
    return Model(memory)


@pytest.fixture
def real(paths: Paths, memory: Memory, model: Model, monkeypatch: pytest.MonkeyPatch) -> Iterator[Services]:
    def summarise(model: Model, note: dict, on_progress: Callable[[float], None]) -> dict:
        model.load()
        for part in range(2):
            model.generate("", "", 10)
            on_progress((part + 1) / 2)
        return {"summary": "Kurz.", "key_points": [], "tasks": [], "topics": [], "model": model.name}

    monkeypatch.setattr(local, "create_engine", lambda store: Engine(memory))
    monkeypatch.setattr(local, "create_encoder", lambda store: Encoder())
    monkeypatch.setattr(local, "create_language_model", lambda store: model)
    monkeypatch.setattr(local, "summarise", summarise)
    monkeypatch.setattr(local, "Microphone", Source)
    monkeypatch.setattr(ModelStore, "is_ready", lambda self, spec: True)
    monkeypatch.setattr(LocalBackend, "require_insights", lambda self: None)
    services = Services(paths, LocalBackend(paths.models))
    services.start()
    yield services
    model.gate.set()
    services.close()


def test_the_real_session_and_pipeline_fit_together(real: Services, monkeypatch: pytest.MonkeyPatch) -> None:
    saved: list[dict] = []
    keep = real.library.save_live_segments

    def watch(note_id: int, payloads: list[dict]) -> None:
        saved.extend(payloads)
        keep(note_id, payloads)

    monkeypatch.setattr(real.library, "save_live_segments", watch)
    monkeypatch.setattr(vad, "SileroScorer", lambda: lambda samples: np.ones(samples.size // vad.FRAME))
    note_id = real.recorder.start(language="de")["note_id"]
    wait_for(lambda: real.recorder.current()["elapsed"] >= 2.0)
    assert real.recorder.current()["segments"] == []
    real.recorder.stop()
    assert real.wait_until_done(10)
    assert [segment["text"] for segment in saved] == ["Guten Morgen."]
    note = real.library.note(note_id)
    assert (note["status"], note["language"], note["engine"]) == ("ready", "de", "fake")
    assert [segment["text"] for segment in note["segments"]] == ["Guten Morgen."]
    assert note["duration"] == pytest.approx(2.0, abs=0.01)
    assert real.audio_path(note_id).suffix == ".flac"


def test_a_missing_microphone_is_replaced_and_said_so(real: Services) -> None:
    real.library.update_settings({"device": "Unplugged"})
    listener = real.bus.listen()
    switched = {"code": "switched", "device": "Built-in"}
    assert real.recorder.start()["notice"] == switched
    assert listener.next(1) == ("recording.notice", switched)
    assert real.recorder.current()["notice"] == switched
    real.recorder.discard()


def test_speech_and_summary_models_never_share_the_memory(
    real: Services, memory: Memory, model: Model
) -> None:
    note_id = add_note(real)
    real.retranscribe(note_id)
    assert real.wait_until_done(5)
    real.request_insights(note_id)
    assert real.wait_until_done(5)
    real.retranscribe(note_id)
    assert real.wait_until_done(5)
    assert model.asked == 2
    assert memory.together == {frozenset({"speech"}), frozenset({"insights"})}


def test_a_recording_interrupts_a_summary_and_waits_for_the_memory(
    real: Services, memory: Memory, model: Model
) -> None:
    note_id = add_note(real)
    model.gate.clear()
    real.request_insights(note_id)
    wait_for(lambda: model.asked == 1)
    real.recorder.start()
    wait_for(lambda: real.recorder.current()["elapsed"] >= 1.0)
    assert memory.loaded == {"insights"}
    model.gate.set()
    wait_for(lambda: memory.loaded == {"speech"})
    assert model.asked == 1
    assert real.library.note(note_id)["insights"] is None
    real.recorder.stop()
    assert real.wait_until_done(10)
    assert real.library.note(note_id)["insights"]["summary"] == "Kurz."
    assert frozenset({"speech", "insights"}) not in memory.together


def test_a_quiet_while_frees_the_memory(real: Services, memory: Memory) -> None:
    note_id = add_note(real)
    real.retranscribe(note_id)
    assert real.wait_until_done(5)
    assert memory.loaded == {"speech"}
    real.backend.release()
    assert memory.loaded == set()


def test_missing_models_are_named(paths: Paths) -> None:
    backend = LocalBackend(paths.models)
    with pytest.raises(Conflict) as refused:
        backend.require_speech()
    assert refused.value.code == "models_missing"
    assert {model["state"] for model in backend.models()} == {"missing"}
    assert backend.models()[0].keys() == {
        "id",
        "label",
        "role",
        "size_mb",
        "required",
        "state",
        "progress",
        "error",
        "error_code",
    }


def test_a_failed_download_is_reported(paths: Paths, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object, **__: object) -> None:
        raise ConnectionError("no route")

    monkeypatch.setattr("huggingface_hub.hf_hub_download", fail)
    backend = LocalBackend(paths.models)
    seen: list[dict] = []
    assert backend.download(catalogue()[0].id, seen.append)["state"] == "downloading"
    wait_for(lambda: seen and seen[-1]["state"] == "error")
    assert seen[-1]["error_code"] == "download_failed"
    assert "Is this computer online" in seen[-1]["error"]
    assert backend.models()[0] == seen[-1]


def test_a_model_that_vanished_fails_the_note_with_a_code(
    real: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    note_id = add_note(real)

    def vanish(store: ModelStore) -> None:
        raise ModelMissing(catalogue()[0])

    monkeypatch.setattr(local, "create_engine", vanish)
    real.retranscribe(note_id)
    assert real.wait_until_done(5)
    assert real.library.note(note_id)["error_code"] == "models_missing"
