from __future__ import annotations

import threading
import time
from contextlib import contextmanager

import numpy as np
import pytest

from voicenotes import live
from voicenotes.audio import files, vad, watch
from voicenotes.audio.decode import load_audio
from voicenotes.audio.vad import FRAME
from voicenotes.errors import MicrophoneError
from voicenotes.live import LiveSession
from voicenotes.types import SAMPLE_RATE, KnownVoice, Transcript, Word

LOW, HIGH = 0.12, 0.3


def by_loudness(samples: np.ndarray) -> np.ndarray:
    return np.minimum(np.abs(samples.reshape(-1, FRAME)).mean(axis=1) * 10, 1.0)


@pytest.fixture(autouse=True)
def simple_detector(monkeypatch):
    monkeypatch.setattr(vad, "SileroScorer", lambda: by_loudness)


@pytest.fixture(autouse=True)
def awake(monkeypatch):
    spans = []

    @contextmanager
    def keep_awake():
        spans.append("begin")
        yield
        spans.append("end")

    monkeypatch.setattr(live, "keep_awake", keep_awake)
    return spans


def spoken(seconds: float, level: float = LOW) -> np.ndarray:
    return np.resize(np.array([level, -level], dtype=np.float32), int(seconds * SAMPLE_RATE))


def silent(seconds: float) -> np.ndarray:
    return np.zeros(int(seconds * SAMPLE_RATE), dtype=np.float32)


class Source:
    device = "Desk"
    replaced = False

    def __init__(self) -> None:
        self.on_audio = None
        self.stopped = False
        self.starts = 0

    def start(self, on_audio) -> None:
        self.starts += 1
        self.on_audio = on_audio

    def stop(self) -> None:
        self.stopped = True

    def play(self, *parts: np.ndarray, block: int = 1600) -> None:
        audio = np.concatenate(parts)
        for start in range(0, audio.size, block):
            self.on_audio(audio[start : start + block])


class Engine:
    name = label = "fake"

    def __init__(self, seconds: float = 0.0, fails_on: int | None = None) -> None:
        self.seconds = seconds
        self.fails_on = fails_on
        self.calls: list[float] = []

    def load(self) -> None:
        pass

    def unload(self) -> None:
        pass

    def transcribe(self, audio, language=None, progress=None) -> Transcript:
        self.calls.append(audio.size / SAMPLE_RATE)
        time.sleep(self.seconds)
        if self.fails_on == len(self.calls):
            raise RuntimeError("out of memory")
        voiced = np.flatnonzero(audio) / SAMPLE_RATE
        words = (Word(float(voiced[0]), float(voiced[-1]), f"Satz{len(self.calls)}."),) if voiced.size else ()
        return Transcript(words, language, audio.size / SAMPLE_RATE, self.name)


class Encoder:
    name = "fake"
    dimension = 2

    def load(self) -> None:
        pass

    def unload(self) -> None:
        pass

    def embed(self, clips) -> np.ndarray:
        vectors = [(1.0, 0.0) if np.abs(clip).max() < (LOW + HIGH) / 2 else (0.0, 1.0) for clip in clips]
        return np.array(vectors, dtype=np.float32).reshape(len(clips), 2)


class Room:
    def __init__(self, tmp_path, **options) -> None:
        self.source = options.pop("source", Source())
        self.events: list[tuple[str, dict]] = []
        self.engine = options.pop("engine", Engine())
        self.path = tmp_path / "note.flac"
        self.session = LiveSession(
            source=self.source,
            engine=self.engine,
            encoder=options.pop("encoder", None),
            target=self.path,
            on_event=lambda name, payload: self.events.append((name, payload)),
            **options,
        )
        self.session.start()

    def named(self, name: str) -> list[dict]:
        return [payload for event, payload in self.events if event == name]

    def wait_for(self, name: str, count: int = 1) -> list[dict]:
        deadline = time.monotonic() + 5
        while len(self.named(name)) < count:
            assert time.monotonic() < deadline, f"{name} never came"
            time.sleep(0.005)
        return self.named(name)


def test_sentences_arrive_while_recording_and_the_last_one_at_stop(tmp_path):
    room = Room(tmp_path)
    room.source.play(silent(1), spoken(2), silent(1), spoken(1.5), silent(1))
    first, second = room.wait_for("recording.segment", 2)
    assert (first["start"], first["end"]) == pytest.approx((1.0, 3.0), abs=0.01)
    assert second["start"] == pytest.approx(4.0, abs=0.01)
    assert first["speaker"] is None
    room.source.play(spoken(1.25))
    assert room.session.stop() == room.path
    last = room.named("recording.segment")[-1]
    assert (last["start"], last["end"]) == pytest.approx((6.5, 7.75), abs=0.01)
    assert room.source.stopped
    assert room.session.state == "stopped"
    assert room.session.segments == room.named("recording.segment")
    assert [payload["key"] for payload in room.session.segments] == [0, 1, 2]
    assert load_audio(room.path).size == 7.75 * SAMPLE_RATE


class Talk(Engine):
    def __init__(self, *lines: tuple[str, float]) -> None:
        super().__init__()
        self.lines = list(lines)

    def transcribe(self, audio, language=None, progress=None) -> Transcript:
        text, confidence = self.lines.pop(0) if self.lines else ("", 1.0)
        words = [
            Word(index * 0.2, index * 0.2 + 0.15, word, confidence) for index, word in enumerate(text.split())
        ]
        return Transcript(tuple(words), language, audio.size / SAMPLE_RATE, self.name)


GERMAN = ("Wir haben das Thema und die Aufgabe.", 0.95)
INVENTED = ("Yeah, I think that's a good", 0.3)
NOTHING = ("", 1.0)


@pytest.fixture
def without_drafts(monkeypatch) -> None:
    monkeypatch.setattr(live, "SHORTEST_DRAFT", 60.0)


def texts_after_two_sentences(tmp_path, *lines: tuple[str, float]) -> list[str]:
    room = Room(tmp_path, engine=Talk(*lines))
    for _ in range(2):
        room.source.play(silent(0.5), spoken(0.7), silent(1.5))
    room.session.stop()
    return [segment["text"] for segment in room.session.segments]


def test_an_invented_sentence_is_left_out_once_the_language_is_known(tmp_path, without_drafts):
    assert texts_after_two_sentences(tmp_path, GERMAN, INVENTED, NOTHING) == [GERMAN[0]]


def test_a_mumbled_first_sentence_stays_while_the_language_is_open(tmp_path, without_drafts):
    assert texts_after_two_sentences(tmp_path, INVENTED, GERMAN) == [INVENTED[0], GERMAN[0]]


def test_mumbled_english_stays_in_an_english_recording(tmp_path, without_drafts):
    clear = ("What did they say about the people?", 0.95)
    assert texts_after_two_sentences(tmp_path, clear, INVENTED) == [clear[0], INVENTED[0]]


def test_the_file_holds_every_sample_in_order(tmp_path):
    room = Room(tmp_path)
    samples = np.random.default_rng(0).uniform(-0.5, 0.5, 5 * SAMPLE_RATE).astype(np.float32)
    room.source.play(samples, block=777)
    room.session.stop()
    np.testing.assert_allclose(load_audio(room.path), samples, atol=1e-4)


def test_the_source_may_reuse_its_buffer(tmp_path):
    room = Room(tmp_path)
    buffer = np.full(1600, 0.25, dtype=np.float32)
    room.source.on_audio(buffer)
    buffer[:] = 0
    room.session.stop()
    assert load_audio(room.path).min() > 0.24


def test_a_pause_leaves_no_hole_in_the_timeline(tmp_path):
    room = Room(tmp_path)
    for _ in range(12):
        room.source.play(silent(0.303), spoken(1.0))
        room.session.pause()
        assert room.session.state == "paused"
        room.source.play(spoken(3))
        room.session.resume()
    room.session.stop()
    assert room.session.elapsed == pytest.approx(12 * 1.303, abs=1e-3)
    assert load_audio(room.path).size == round(12 * 1.303 * SAMPLE_RATE)
    segments = room.session.segments
    assert len(segments) == 12
    for index, segment in enumerate(segments):
        assert segment["start"] == pytest.approx(index * 1.303 + 0.303, abs=0.005)
        assert segment["end"] == pytest.approx((index + 1) * 1.303, abs=0.005)


def test_level_comes_about_ten_times_a_second(tmp_path):
    room = Room(tmp_path)
    room.source.play(silent(1), spoken(2, HIGH), block=160)
    room.session.stop()
    levels = room.named("recording.level")
    assert len(levels) == 30
    assert levels[5]["level"] == 0
    assert not levels[5]["speech"]
    assert levels[-1]["level"] > 0.9
    assert levels[-1]["speech"]
    assert levels[-1]["elapsed"] == pytest.approx(3.0)


def test_a_draft_shows_the_running_sentence_and_is_cleared(tmp_path):
    room = Room(tmp_path)
    room.source.play(silent(0.5), spoken(3))
    (draft,) = room.wait_for("recording.draft")
    assert draft["text"]
    assert draft["start"] < 0.5
    room.source.play(silent(1))
    room.wait_for("recording.segment")
    assert room.wait_for("recording.draft", 2)[-1]["text"] == ""
    room.session.stop()


def test_a_slow_engine_loses_no_audio_and_writes_no_drafts_when_late(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "PATIENCE", 0.1)
    room = Room(tmp_path, engine=Engine(seconds=0.3))
    for _ in range(20):
        room.source.play(spoken(2), silent(1))
    started = time.monotonic()
    room.session.stop()
    assert time.monotonic() - started < 1.0
    assert load_audio(room.path).size == 60 * SAMPLE_RATE
    count = len(room.events)
    assert len(room.session.segments) < 5
    time.sleep(0.5)
    assert len(room.events) == count


def test_a_huge_backlog_stays_bounded(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "MOST_WAITING", 10.0)
    monkeypatch.setattr(live, "PATIENCE", 0.1)
    room = Room(tmp_path, engine=Engine(seconds=0.5))
    for _ in range(20):
        room.source.play(spoken(2), silent(1))
    deadline = time.monotonic() + 5
    while room.session.elapsed < 60 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert sum(utterance.seconds for utterance in room.session._waiting) <= 10.0
    room.session.stop()


def test_an_engine_error_costs_one_sentence_only(tmp_path):
    room = Room(tmp_path, engine=Engine(fails_on=1))
    room.source.play(spoken(2), silent(1), spoken(2), silent(1))
    room.session.stop()
    assert len(room.session.segments) == 1
    assert room.session.state == "stopped"
    assert load_audio(room.path).size == 6 * SAMPLE_RATE


def test_an_engine_that_cannot_load_does_not_stop_the_recording(tmp_path):
    engine = Engine()
    engine.load = lambda: (_ for _ in ()).throw(RuntimeError("no memory"))
    room = Room(tmp_path, engine=engine)
    room.source.play(spoken(2), silent(1))
    room.session.stop()
    assert load_audio(room.path).size == 3 * SAMPLE_RATE


def test_a_vanished_microphone_leaves_a_silent_gap_and_the_recording_goes_on(tmp_path, monkeypatch):
    monkeypatch.setattr(watch, "LOST_AFTER", 0.3)
    room = Room(tmp_path)
    room.source.play(silent(0.5), spoken(2))
    started = time.monotonic()
    assert room.wait_for("recording.notice") == [{"code": "searching", "device": "Desk"}]
    assert room.session.notice == {"code": "searching", "device": "Desk"}
    assert room.session.state == "recording"
    time.sleep(0.3)
    shortest_gap = time.monotonic() - started
    room.source.play(spoken(2))
    assert room.wait_for("recording.notice", 2)[1] == {"code": "clear", "device": "Desk"}
    longest_gap = time.monotonic() - started
    assert room.session.notice is None
    room.session.stop()
    assert room.source.starts >= 2
    assert room.named("recording.failed") == []
    seconds = load_audio(room.path).size / SAMPLE_RATE
    assert shortest_gap - 0.3 < seconds - 4.5 < longest_gap + 0.1
    first, second = room.session.segments
    assert first["end"] == pytest.approx(2.5, abs=0.01)
    assert second["end"] == pytest.approx(seconds, abs=0.01)


def test_silence_while_paused_leaves_no_trace(tmp_path, monkeypatch):
    monkeypatch.setattr(watch, "LOST_AFTER", 0.1)
    room = Room(tmp_path)
    room.source.play(spoken(1))
    room.session.pause()
    time.sleep(0.4)
    assert room.session.state == "paused"
    room.source.play(spoken(1))
    room.session.resume()
    room.source.play(spoken(1))
    room.session.stop()
    assert room.named("recording.failed") == []
    assert load_audio(room.path).size == 2 * SAMPLE_RATE


def test_a_replaced_or_mute_microphone_is_reported(tmp_path):
    source = Source()
    source.replaced = True
    room = Room(tmp_path, source=source)
    assert room.session.notice == {"code": "switched", "device": "Desk"}
    room.source.play(silent(6))
    room.source.play(spoken(1))
    room.session.stop()
    assert [notice["code"] for notice in room.named("recording.notice")] == ["switched", "silent", "switched"]
    assert load_audio(room.path).size == 7 * SAMPLE_RATE


def test_a_click_leaves_no_draft_behind(tmp_path):
    room = Room(tmp_path)
    room.source.play(silent(1), spoken(0.03, 0.9), silent(1))
    time.sleep(0.4)
    room.source.play(silent(1))
    room.session.stop()
    assert room.named("recording.draft") == []
    assert room.session.segments == []


def test_a_failing_speech_detector_costs_live_text_but_no_audio(tmp_path, monkeypatch):
    def fail(samples):
        raise RuntimeError("onnxruntime failed")

    room = Room(tmp_path)
    room.source.play(silent(0.5), spoken(2), silent(1))
    room.wait_for("recording.segment")
    monkeypatch.setattr(room.session._splitter, "_scorer", fail)
    room.source.play(spoken(3), silent(1), spoken(2))
    assert room.session.stop() == room.path
    assert room.session.state == "stopped"
    assert len(room.session.segments) == 1
    assert room.session._writer._file.closed
    assert load_audio(room.path).size == 9.5 * SAMPLE_RATE


def test_the_computer_stays_awake_until_the_recording_ends(tmp_path, awake):
    room = Room(tmp_path)
    room.source.play(spoken(1))
    room.wait_for("recording.level")
    assert awake == ["begin"]
    room.session.stop()
    assert awake == ["begin", "end"]


def test_a_full_disk_ends_the_recording_with_a_clear_message(tmp_path, monkeypatch):
    room = Room(tmp_path)
    room.source.play(spoken(4))
    monkeypatch.setattr(files.shutil, "disk_usage", lambda _: type("Usage", (), {"free": 0})())
    room.source.play(spoken(3))
    (failure,) = room.wait_for("recording.failed")
    assert failure["code"] == "disk_full"
    room.session.stop()
    assert load_audio(room.path).size >= 5 * SAMPLE_RATE


def test_a_microphone_that_does_not_open_leaves_nothing_behind(tmp_path):
    class Closed(Source):
        def start(self, on_audio) -> None:
            raise MicrophoneError("no permission")

    session = LiveSession(
        source=Closed(), engine=Engine(), encoder=None, target=tmp_path / "x.flac", on_event=lambda *_: None
    )
    with pytest.raises(MicrophoneError):
        session.start()
    assert list(tmp_path.iterdir()) == []


def test_discard_removes_the_file(tmp_path):
    room = Room(tmp_path)
    room.source.play(spoken(2))
    room.session.discard()
    assert not room.path.exists()
    assert room.source.stopped


def test_a_broken_listener_of_events_does_not_stop_the_recording(tmp_path):
    source = Source()

    def refuse(name, payload):
        raise RuntimeError("closed tab")

    session = LiveSession(
        source=source, engine=Engine(), encoder=None, target=tmp_path / "x.flac", on_event=refuse
    )
    session.start()
    source.play(spoken(2), silent(1))
    session.stop()
    assert session.state == "stopped"
    assert load_audio(tmp_path / "x.flac").size == 3 * SAMPLE_RATE


def test_two_people_get_two_colours_and_a_saved_voice_its_own(tmp_path):
    teacher = KnownVoice(7, "Frau Post", np.array([0.0, 1.0], dtype=np.float32), color=2)
    room = Room(tmp_path, encoder=Encoder(), voices=[teacher], first_color=2)
    room.source.play(spoken(3, LOW), silent(1), spoken(3, HIGH), silent(1), spoken(3, LOW), silent(1))
    room.session.stop()
    speakers = [segment["speaker"] for segment in room.session.segments]
    student = {"key": 1, "position": 1, "label": None, "color": 2, "voice_id": None}
    assert speakers[0] == speakers[2] == student
    assert speakers[1] == {"key": 2, "position": 2, "label": "Frau Post", "color": 2, "voice_id": 7}


def test_segments_can_be_read_while_they_are_written(tmp_path):
    room = Room(tmp_path, encoder=Encoder())
    errors = []
    done = threading.Event()

    def read():
        while not done.is_set():
            try:
                room.session.segments  # noqa: B018
            except Exception as error:
                errors.append(error)

    reader = threading.Thread(target=read)
    reader.start()
    for _ in range(6):
        room.source.play(spoken(2.1, LOW), silent(0.7), spoken(2.1, HIGH), silent(0.7))
    room.session.stop()
    done.set()
    reader.join()
    assert errors == []
    assert len(room.session.segments) == 12
