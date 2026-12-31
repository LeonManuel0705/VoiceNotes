from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

import pytest
from conftest import FakeBackend, wait_for, write_tone

from voicenotes.config import Paths
from voicenotes.errors import MicrophoneError
from voicenotes.services import Services, Upload
from voicenotes.services.titles import file_suffix, file_title, recording_title
from voicenotes.store import Conflict

VOICE = {"key": "a", "position": 1, "label": None, "color": 0, "voice_id": None}


def test_a_recording_becomes_a_note(services: Services, backend: FakeBackend) -> None:
    folder = services.library.create_folder("Bio")["id"]
    recording = services.recorder.start(folder_id=folder, language="de")
    assert (recording["state"], recording["folder_id"], recording["language"]) == ("recording", folder, "de")
    session = backend.sessions[0]
    session.hear(3)
    session.say(1, 0.0, 2.0, "Guten Morgen.", VOICE)
    assert services.recorder.current()["segments"][0]["text"] == "Guten Morgen."
    note = services.recorder.stop()
    assert note["status"] == "processing"
    assert services.recorder.current() is None
    assert services.wait_until_done(5)
    finished = services.library.note(note["id"])
    assert finished["status"] == "ready"
    assert finished["has_audio"] is True
    assert len(finished["segments"]) == 3
    assert len(finished["signature"]) == 72


def test_live_text_stays_readable_while_the_final_pass_runs(services: Services, backend: FakeBackend) -> None:
    backend.gate.clear()
    services.recorder.start()
    backend.sessions[0].hear(3)
    backend.sessions[0].say(2, 2.5, 3.0, "Zweitens.", None)
    backend.sessions[0].say(1, 0.0, 2.0, "Erstens.", VOICE)
    backend.sessions[0].say(1, 0.0, 2.0, "Erstens verbessert.", VOICE)
    note_id = services.recorder.stop()["id"]
    wait_for(lambda: backend.analysed)
    note = services.library.note(note_id)
    assert note["status"] == "processing"
    assert [segment["text"] for segment in note["segments"]] == ["Erstens verbessert.", "Zweitens."]


def test_a_failed_final_pass_keeps_live_text_and_audio(services: Services, backend: FakeBackend) -> None:
    backend.error = RuntimeError("out of memory")
    services.recorder.start()
    backend.sessions[0].hear(3)
    backend.sessions[0].say(1, 0.0, 2.0, "Guten Morgen.", VOICE)
    note_id = services.recorder.stop()["id"]
    assert services.wait_until_done(5)
    note = services.library.note(note_id)
    assert note["status"] == "ready"
    assert "out of memory" in note["error"]
    assert note["error_code"] == "failed"
    assert note["segments"][0]["text"] == "Guten Morgen."
    assert services.audio_path(note_id).is_file()
    backend.error = None
    services.retranscribe(note_id)
    assert services.wait_until_done(5)
    assert services.library.note(note_id)["error_code"] is None


def test_only_one_recording_at_a_time(services: Services) -> None:
    services.recorder.start()
    with pytest.raises(Conflict) as refused:
        services.recorder.start()
    assert refused.value.code == "recording_active"


def test_a_missing_microphone_leaves_no_note(services: Services, backend: FakeBackend) -> None:
    backend.start_error = MicrophoneError("No microphone found.")
    with pytest.raises(MicrophoneError) as refused:
        services.recorder.start()
    assert refused.value.code == "microphone"
    assert services.library.list_notes() == []
    assert list(services.paths.recordings.iterdir()) == []
    backend.start_error = None
    services.recorder.start()
    assert len(backend.sessions) == 1


def test_discarding_removes_note_and_audio(services: Services, backend: FakeBackend) -> None:
    services.recorder.start()
    backend.sessions[0].hear(1)
    services.recorder.discard()
    assert services.library.list_notes() == []
    assert list(services.paths.recordings.iterdir()) == []
    assert backend.recording is False


def test_pausing_twice_reaches_the_session_once(services: Services, backend: FakeBackend) -> None:
    services.recorder.start()
    services.recorder.switch("paused")
    assert services.recorder.switch("paused")["state"] == "paused"
    assert services.recorder.switch("recording")["state"] == "recording"
    assert backend.sessions[0].calls == ["start", "pause", "resume"]


def test_without_a_recording_there_is_nothing_to_do(services: Services) -> None:
    recorder = services.recorder
    for action in (recorder.stop, recorder.discard, lambda: recorder.switch("paused")):
        with pytest.raises(Conflict) as refused:
            action()
        assert refused.value.code == "no_recording"


def test_an_unplugged_microphone_saves_what_was_heard(services: Services, backend: FakeBackend) -> None:
    listener = services.bus.listen()
    note_id = services.recorder.start()["note_id"]
    backend.sessions[0].hear(2)
    failure = {"message": "The microphone is gone.", "code": "microphone"}
    backend.sessions[0].on_event("recording.failed", failure)
    wait_for(lambda: services.library.note(note_id)["status"] == "ready")
    seen = []
    while event := listener.next(0):
        seen.append(event)
    names = [name for name, _ in seen]
    assert names.index("recording.failed") < names.index("recording.stopped")
    assert ("recording.failed", failure) in seen
    assert services.recorder.current() is None


def test_imports_wait_for_a_running_recording(services: Services, backend: FakeBackend, tmp_path) -> None:
    from conftest import write_tone

    from voicenotes.services import Upload

    services.recorder.start()
    backend.sessions[0].hear(1)
    services.import_files([Upload(write_tone(tmp_path / "a.flac"), "a.flac")])
    assert not services._worker.wait_until_done(0.1)
    assert backend.analysed == []
    services.recorder.stop()
    assert services.wait_until_done(5)
    assert [options["note"]["source"] for options in backend.analysed] == ["microphone", "file"]
    assert backend.most_running == 1


def test_a_recording_in_progress_cannot_be_deleted(services: Services) -> None:
    note_id = services.recorder.start()["note_id"]
    with pytest.raises(Conflict) as refused:
        services.delete_note(note_id)
    assert refused.value.code == "recording_active"


def test_closing_during_a_recording_loses_nothing(paths: Paths) -> None:
    backend = FakeBackend()
    services = Services(paths, backend)
    services.start()
    note_id = services.recorder.start()["note_id"]
    backend.sessions[0].hear(2)
    backend.sessions[0].say(1, 0.0, 2.0, "Guten Morgen.", VOICE)
    services.close()
    again = Services(paths, FakeBackend())
    assert again.library.note(note_id)["segments"][0]["text"] == "Guten Morgen."
    again.start()
    assert again.wait_until_done(5)
    assert again.library.note(note_id)["status"] == "ready"
    again.close()


def test_titles_say_when_or_what() -> None:
    moment = datetime(2026, 3, 9, 8, 5)
    assert recording_title(moment, "de") == "Aufnahme, 9. März"
    assert recording_title(moment, "en") == "Recording, March 9"
    assert recording_title(moment, "de", "Biologie") == "Biologie, 9. März"
    assert recording_title(moment, "en", "Biology") == "Biology, March 9"
    assert file_title("Biologie Stunde 3.m4a") == "Biologie Stunde 3"
    assert file_title("C:\\Aufnahmen\\Physik.wav") == "Physik"
    assert file_title("../../etc/passwd") == "passwd"
    assert file_title("U\u0308bung.mp3") == "Übung"
    assert file_title("") == "Audio"
    assert len(file_title("a" * 400 + ".mp3")) == 200
    assert [file_suffix(name) for name in ("a.MP3", "a.p/../h", "a", "a.exe;rm", "a.verylongone")] == [
        ".mp3",
        "",
        "",
        "",
        "",
    ]


@pytest.mark.parametrize(
    ("setting", "browser", "start"), [("auto", "de", "Aufnahme"), ("en", "de", "Recording")]
)
def test_titles_follow_the_interface_language(
    services: Services, setting: str, browser: str, start: str
) -> None:
    services.library.update_settings({"interface_language": setting})
    note_id = services.recorder.start(browser_language=browser)["note_id"]
    assert services.library.note(note_id)["title"].startswith(start)


def test_voices_keep_their_color_when_the_recording_stops(services: Services, backend: FakeBackend) -> None:
    services.recorder.start()
    session = backend.sessions[0]
    session.hear(12)
    session.say(1, 0.0, 12.0, "Alles von einer Stimme.", {**VOICE, "color": 6})
    note_id = services.recorder.stop()["id"]
    assert services.wait_until_done(5)
    speakers = services.library.note(note_id)["speakers"]
    assert speakers[0]["color"] == 6
    assert speakers[1]["color"] != 6


def test_the_last_sentence_is_saved_with_the_note(services: Services, backend: FakeBackend) -> None:
    backend.gate.clear()
    services.recorder.start()
    session = backend.sessions[0]
    session.hear(5)
    session.say(0, 0.0, 2.0, "Guten Morgen.", VOICE)
    session.last_words = (1, 3.0, 5.0, "Bis Donnerstag.", VOICE)
    note_id = services.recorder.stop()["id"]
    wait_for(lambda: backend.analysed)
    texts = [segment["text"] for segment in services.library.note(note_id)["segments"]]
    assert texts == ["Guten Morgen.", "Bis Donnerstag."]


def test_a_voice_recognised_late_names_its_first_sentences(services: Services, backend: FakeBackend) -> None:
    backend.gate.clear()
    note_id = services.recorder.start()["note_id"]
    session = backend.sessions[0]
    session.hear(3)
    session.say(0, 0.0, 2.0, "Guten Morgen.", VOICE)
    session.said[0] = {**session.said[0], "speaker": {**VOICE, "label": "Frau Lindner"}}
    assert services.recorder.current()["segments"][0]["speaker"]["label"] == "Frau Lindner"
    services.recorder.stop()
    wait_for(lambda: backend.analysed)
    assert services.library.note(note_id)["speakers"][0]["label"] == "Frau Lindner"


def test_the_microphone_of_the_settings_is_used_unless_another_is_named(
    services: Services, backend: FakeBackend
) -> None:
    services.recorder.start()
    services.recorder.discard()
    services.library.update_settings({"device": "USB Mic"})
    services.recorder.start()
    services.recorder.discard()
    services.recorder.start(device="Headset")
    assert backend.devices_asked == [None, "USB Mic", "Headset"]


def test_a_notice_is_told_and_survives_a_reload(services: Services, backend: FakeBackend) -> None:
    assert services.recorder.start()["notice"] is None
    listener = services.bus.listen()
    session = backend.sessions[0]
    searching = {"code": "searching", "device": "USB Mic"}
    session.warn("searching", "USB Mic")
    assert services.recorder.current()["notice"] == searching
    assert listener.next(0) == ("recording.notice", searching)
    session.warn("clear", "USB Mic")
    assert services.recorder.current()["notice"] is None
    assert listener.next(0)[1]["code"] == "clear"
    assert services.recorder.current()["state"] == "recording"


def broken(*_: object, **__: object) -> None:
    error = sqlite3.OperationalError("database or disk is full")
    error.sqlite_errorcode = sqlite3.SQLITE_FULL
    raise error


@pytest.mark.parametrize("failing", ["set_status", "save_live_segments"])
def test_stop_always_closes_the_microphone_and_goes_on(
    services: Services, backend: FakeBackend, monkeypatch: pytest.MonkeyPatch, failing: str
) -> None:
    note_id = services.recorder.start()["note_id"]
    backend.sessions[0].hear(3)
    with monkeypatch.context() as patch:
        patch.setattr(services.library, failing, broken)
        assert services.recorder.stop()["status"] == "processing"
        services.recorder.wait_until_finished(5)
    assert backend.sessions[0].calls == ["start", "stop"]
    assert services.recorder.current() is None
    assert backend.recording is False
    assert services.wait_until_done(5)
    assert services.library.note(note_id)["status"] == "ready"


def test_a_failed_discard_releases_the_worker(
    services: Services, backend: FakeBackend, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    services.recorder.start()
    with monkeypatch.context() as patch:
        patch.setattr(services.library, "erase_note", broken)
        with pytest.raises(sqlite3.OperationalError):
            services.recorder.discard()
    assert backend.sessions[0].calls == ["start", "discard"]
    note_id = services.import_files([Upload(write_tone(tmp_path / "a.flac"), "A.flac")])[0]["id"]
    assert services.wait_until_done(5)
    assert services.library.note(note_id)["status"] == "ready"


def test_quitting_with_a_broken_library_still_stops_the_recording(
    paths: Paths, backend: FakeBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    services = Services(paths, backend)
    services.start()
    services.recorder.start()
    monkeypatch.setattr(services.library, "set_status", broken)
    services.close()
    assert backend.sessions[0].calls == ["start", "stop"]


@pytest.mark.parametrize(
    ("code", "reason"), [("disk_full", "disk_full"), ("microphone", "microphone"), ("damaged", "failed")]
)
def test_a_note_remembers_why_its_recording_broke_off(
    services: Services, backend: FakeBackend, code: str, reason: str
) -> None:
    note_id = services.recorder.start()["note_id"]
    backend.sessions[0].hear(2)
    listener = services.bus.listen()
    backend.sessions[0].on_event("recording.failed", {"message": "Gone.", "code": code})
    wait_for(lambda: services.library.note(note_id)["status"] == "ready")
    stopped = next(data for name, data in iter(lambda: listener.next(1), None) if name == "recording.stopped")
    assert stopped["broke_off"] == reason
    note = services.library.note(note_id)
    assert (note["broke_off"], note["error_code"]) == (reason, None)
    services.retranscribe(note_id)
    assert services.wait_until_done(5)
    assert services.library.note(note_id)["broke_off"] == reason
    assert services.update_note(note_id, {"broke_off": None})["broke_off"] is None


def test_a_recording_that_was_stopped_did_not_break_off(services: Services) -> None:
    services.recorder.start()
    assert services.recorder.stop()["broke_off"] is None


def test_a_recording_knows_the_folder_its_note_was_moved_to(services: Services) -> None:
    folder = services.library.create_folder("Schule")["id"]
    below = services.library.create_folder("Bio", folder)["id"]
    note_id = services.recorder.start()["note_id"]
    services.update_note(note_id, {"folder_id": below})
    assert services.recorder.switch("paused")["folder_id"] == below
    services.library.delete_folder(below)
    assert services.recorder.current()["folder_id"] == folder
