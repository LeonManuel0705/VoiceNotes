from __future__ import annotations

import sys
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
from conftest import names, wait_for, write_tone

from voicenotes.config import Paths
from voicenotes.demo import DemoBackend, seed
from voicenotes.demo import seed as seeding
from voicenotes.demo import session as session_module
from voicenotes.demo.lessons import IMPORTED, LIVE, SEEDED
from voicenotes.demo.script import analyse_lesson, perform
from voicenotes.demo.seed import school_day
from voicenotes.services import Services, Upload
from voicenotes.store import Library

seed_module = sys.modules["voicenotes.demo.seed"]

CLEAR = {"code": "clear", "device": "Demo microphone"}


@pytest.fixture(scope="module")
def seeded_home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    home = tmp_path_factory.mktemp("demo")
    seed(Paths(home))
    return home


@pytest.fixture
def demo(seeded_home: Path) -> Iterator[Services]:
    services = Services(Paths(seeded_home), DemoBackend(pace=0.01))
    services.start()
    yield services
    services.close()


def test_every_screen_has_something_to_show(demo: Services) -> None:
    notes = {note["title"]: note for note in demo.library.list_notes()}
    assert len(notes) >= 10
    assert {folder["name"] for folder in demo.library.list_folders()} == {
        "Biologie",
        "Deutsch",
        "Geschichte",
        "Physik",
    }
    assert {note["status"] for note in notes.values()} == {"ready", "failed"}
    assert {note["language"] for note in notes.values()} == {"de", "en"}
    long_note = demo.library.note(notes["Fotosynthese: Lichtreaktion und Calvin-Zyklus"]["id"])
    assert len(long_note["segments"]) >= 60
    assert 900 <= long_note["duration"] <= 1500
    spoken = {segment["id"]: segment for segment in long_note["segments"]}
    tasks = long_note["insights"]["tasks"]
    assert len(tasks) == 4
    assert [task["start"] for task in tasks] == [spoken[task["segment_id"]]["start"] for task in tasks]
    assert "14. Januar" in spoken[tasks[2]["segment_id"]]["text"]
    assert long_note["speakers"][0]["label"] == "Frau Lindner"
    hidden = [note for note in notes.values() if any(speaker["hidden"] for speaker in note["speakers"])]
    assert len(hidden) == 1
    assert [voice["name"] for voice in demo.library.list_voices()] == ["Frau Lindner"]
    assert demo.library.list_vocabulary()


def test_seeded_audio_plays_and_follows_the_text(demo: Services) -> None:
    for note in demo.library.list_notes():
        if note["status"] != "ready":
            continue
        assert demo.audio_path(note["id"]).stat().st_size > 10_000
        assert len(note["signature"]) == 72
    note = demo.library.note(demo.library.list_notes(query="weimarer")[0]["id"])
    audio = demo.backend.load_audio(demo.audio_path(note["id"]))
    assert len(audio) / 16_000 == pytest.approx(note["duration"], abs=0.05)
    first, second = note["segments"][:2]
    spoken = audio[int(first["start"] * 16_000) : int(first["end"] * 16_000)]
    silent = audio[int(first["end"] * 16_000) + 400 : int(second["start"] * 16_000) - 400]
    assert np.abs(spoken).mean() > 5 * np.abs(silent).mean()
    assert np.abs(audio).max() < 0.25


@pytest.mark.parametrize(
    "lesson",
    [lesson for lesson in (*SEEDED, LIVE, IMPORTED) if lesson.turns],
    ids=lambda lesson: lesson.title,
)
def test_lessons_are_consistent(lesson) -> None:
    analysis = analyse_lesson(lesson, {"Frau Lindner": 1})
    ends = [segment.end for segment in analysis.segments]
    starts = [segment.start for segment in analysis.segments]
    assert all(start >= end for start, end in zip(starts[1:], ends, strict=False))
    assert analysis.duration >= ends[-1]
    assert 2 <= len(analysis.speakers) <= 5
    assert lesson.insights and lesson.insights["summary"] and lesson.insights["key_points"]
    for _, quote in lesson.insights["tasks"]:
        assert sum(quote in segment.text for segment in analysis.segments) == 1
    everything = " ".join([lesson.title, *(text for _, text in lesson.turns), lesson.insights["summary"]])
    assert "–" not in everything and "—" not in everything
    assert {*lesson.named, *lesson.hidden, *lesson.recognised} <= {name for name, _ in lesson.turns}


def test_seeding_again_changes_nothing(demo: Services, seeded_home: Path) -> None:
    before = len(demo.library.list_notes())
    seeding(Paths(seeded_home))
    assert len(demo.library.list_notes()) == before


def test_a_demo_recording_talks_like_a_real_one(demo: Services) -> None:
    listener = demo.bus.listen()
    note_id = demo.recorder.start(browser_language="de")["note_id"]
    seen: dict[str, list] = {}

    def heard_enough() -> bool:
        while event := listener.next(0):
            seen.setdefault(event[0], []).append(event[1])
        return len(seen.get("recording.segment", [])) >= 4

    wait_for(heard_enough, 10)
    demo.recorder.stop()
    assert demo.wait_until_done(10)
    first = seen["recording.segment"][0]
    assert first["text"] == "Dann fangen wir an."
    assert first["speaker"]["label"] == "Frau Lindner"
    assert set(first["speaker"]) == {"key", "position", "label", "color", "voice_id"}
    assert all(set(level) == {"level", "elapsed", "speech"} for level in seen["recording.level"])
    assert seen["recording.draft"][0]["text"] == "Dann"
    note = demo.library.note(note_id)
    assert (note["status"], note["example"]) == ("ready", False)
    assert note["segments"][0]["words"]
    demo.delete_note(note_id)


def test_a_demo_import_and_its_insights(demo: Services, tmp_path: Path) -> None:
    listener = demo.bus.listen()
    note_id = demo.import_files([Upload(write_tone(tmp_path / "x.flac", 20), "Erdkunde.m4a")])[0]["id"]
    assert demo.wait_until_done(10)
    note = demo.library.note(note_id)
    assert (note["title"], note["status"], note["example"]) == ("Erdkunde", "ready", False)
    assert all(other["example"] for other in demo.library.list_notes() if other["id"] != note_id)
    assert note["segments"][-1]["end"] <= note["duration"] == pytest.approx(20, abs=0.01)
    stages = []
    while event := listener.next(0):
        if event[0] == "note.progress" and event[1]["stage"] not in stages:
            stages.append(event[1]["stage"])
    assert stages == ["decode", "listen", "speakers", "write"]
    demo.request_insights(note_id)
    assert demo.wait_until_done(10)
    assert "Passat" in demo.library.note(note_id)["insights"]["summary"]
    demo.delete_note(note_id)


def test_retranscribing_a_demo_note_brings_back_its_text(demo: Services) -> None:
    note_id = demo.library.list_notes(query="versailler")[0]["id"]
    before = demo.library.note(note_id)
    demo.library.update_segment(before["segments"][0]["id"], {"text": "Etwas anderes"})
    demo.retranscribe(note_id, discard_edits=True)
    assert demo.wait_until_done(10)
    after = demo.library.note(note_id)
    assert after["example"] is True
    assert [segment["text"] for segment in after["segments"]] == [
        segment["text"] for segment in before["segments"]
    ]
    assert [speaker["label"] for speaker in after["speakers"]] == [
        speaker["label"] for speaker in before["speakers"]
    ]
    assert " ".join(text for _, _, text in after["segments"][0]["words"]) == after["segments"][0]["text"]


def test_a_demo_download_finishes(demo: Services) -> None:
    listener = demo.bus.listen()
    assert demo.download_model("demo-whisper")["state"] == "downloading"
    wait_for(lambda: all(model["state"] == "ready" for model in demo.backend.models()))
    progress = []
    while event := listener.next(0.1):
        progress.append(event[1]["progress"])
    assert progress == sorted(progress) and progress[-1] == 1.0


def test_the_script_speaks_at_a_human_pace() -> None:
    segments = perform(LIVE)
    words = sum(len(segment.words) for segment in segments)
    assert 1.5 < words / segments[-1].end < 3.5


@pytest.mark.parametrize(
    "today", [datetime(2026, 12, 31, 10), datetime(2027, 1, 2, 10), datetime(2026, 11, 15, 10)]
)
def test_lessons_happen_on_school_days(today: datetime) -> None:
    for lesson in SEEDED:
        day = school_day(lesson, today)
        assert day.weekday() < 5
        assert day < today
        assert (day.month, day.day) < (12, 22)


@pytest.mark.parametrize("trouble", ["silent", "switched", "searching"])
def test_a_demo_recording_can_pretend_microphone_trouble(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, trouble: str
) -> None:
    monkeypatch.setattr(session_module, "TROUBLE_SECONDS", 8.0)
    seen: list[tuple[str, dict]] = []
    session = DemoBackend(pace=0.01, trouble=trouble).open_session(
        target=tmp_path / "demo.flac",
        device=None,
        language=None,
        voices=[],
        vocabulary=[],
        drop_hesitations=True,
        first_color=0,
        on_event=lambda name, payload: seen.append((name, payload)),
    )
    session.start()
    wait_for(lambda: len(session.segments) >= 3 and ("recording.notice", CLEAR) in seen, 10)
    session.stop()
    names = [name for name, _ in seen]
    start = names.index("recording.notice")
    end = names.index("recording.notice", start + 1)
    assert seen[start][1] == {"code": trouble, "device": "Demo microphone"}
    assert seen[end][1] == CLEAR
    assert session.notice is None
    levels = [payload["level"] for name, payload in seen[start:end] if name == "recording.level"]
    assert (max(levels) == 0) is (trouble != "switched")
    assert ("recording.segment" in names[start:end]) is (trouble == "switched")
    starts = [segment["start"] for segment in session.segments]
    assert starts == sorted(starts)


def test_an_update_of_the_demo_never_takes_notes_of_the_user(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = Paths(tmp_path)
    seed(paths)
    monkeypatch.setattr(seed_module, "VERSION", "next")
    library = Library(paths.database)
    first = library.list_notes()[0]
    library.update_note(first["id"], {"title": "Umbenannt"})
    library.close()
    seed(paths)
    library = Library(paths.database)
    assert "Umbenannt" not in names(library.list_notes())
    write_tone(paths.recordings / "20261230-101010-aaaaaaaa.flac")
    library.create_note(
        title="Echt", source="microphone", status="ready", audio_file="20261230-101010-aaaaaaaa.flac"
    )
    library.close()
    monkeypatch.setattr(seed_module, "VERSION", "after that")
    seed(paths)
    library = Library(paths.database)
    assert "Echt" in names(library.list_notes())
    library.close()
    assert (paths.recordings / "20261230-101010-aaaaaaaa.flac").is_file()


def test_a_demo_that_was_cut_off_is_built_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paths = Paths(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(seed_module, "murmur", lambda *_, **__: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            seed(paths)
    seed(paths)
    library = Library(paths.database)
    assert len(library.list_notes()) == len(SEEDED)
    library.close()
