from __future__ import annotations

import errno
import sqlite3
import threading
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import av
import numpy as np
import pytest
from conftest import LESSON, FakeBackend, add_note, analysis_of, names, wait_for, write_tone

from voicenotes.config import Paths
from voicenotes.errors import DamagedAudio, DiskFull, ModelMissing, NoAudio, NoSpeech, VoiceNotesError
from voicenotes.services import Preempted, Services, Upload
from voicenotes.services.exports import export_folder, export_note
from voicenotes.services.playback import plays_in_browsers
from voicenotes.store import Conflict, Library, NotFound
from voicenotes.store.database import timestamp


def bring_in(services: Services, folder: Path, *file_names: str) -> list[int]:
    uploads = [Upload(write_tone(folder / f"{place}.flac"), name) for place, name in enumerate(file_names)]
    return [note["id"] for note in services.import_files(uploads)]


def test_files_are_processed_one_after_the_other(
    services: Services, backend: FakeBackend, tmp_path: Path
) -> None:
    ids = bring_in(services, tmp_path, "Eins.flac", "Zwei.mp3", "Drei.wav")
    assert services.wait_until_done(5)
    assert backend.most_running == 1
    assert [options["note"]["id"] for options in backend.analysed] == ids
    assert names(services.library.list_notes()) == ["Drei", "Zwei", "Eins"]
    assert {note["status"] for note in services.library.list_notes()} == {"ready"}


def test_a_broken_file_fails_with_a_reason_and_the_queue_goes_on(services: Services, tmp_path: Path) -> None:
    broken = tmp_path / "broken"
    broken.write_bytes(b"this is no audio" * 50)
    note = services.import_files([Upload(broken, "Kaputt.mp3")])[0]
    good = bring_in(services, tmp_path, "Gut.flac")[0]
    assert services.wait_until_done(5)
    failed = services.library.note(note["id"])
    assert failed["status"] == "failed"
    assert failed["error"]
    assert failed["error_code"] == "damaged"
    assert services.library.note(good)["status"] == "ready"


def test_formats_browsers_cannot_play_are_converted(services: Services, tmp_path: Path) -> None:
    note_id = bring_in(services, tmp_path, "Vorlesung.mkv")[0]
    assert services.wait_until_done(5)
    assert services.audio_path(note_id).suffix == ".flac"
    assert len(list(services.paths.recordings.iterdir())) == 1


def test_audio_goes_away_when_the_user_does_not_keep_it(services: Services, tmp_path: Path) -> None:
    services.library.update_settings({"keep_audio": False})
    note_id = bring_in(services, tmp_path, "Eins.flac")[0]
    assert services.wait_until_done(5)
    note = services.library.note(note_id)
    assert (note["status"], note["has_audio"]) == ("ready", False)
    assert len(note["signature"]) == 72
    assert list(services.paths.recordings.iterdir()) == []
    for action in (services.audio_path, services.retranscribe):
        with pytest.raises(NotFound) as refused:
            action(note_id)
        assert refused.value.code == "no_audio"


def test_audio_stays_when_the_transcription_failed(
    services: Services, backend: FakeBackend, tmp_path: Path
) -> None:
    services.library.update_settings({"keep_audio": False})
    backend.error = RuntimeError("no memory")
    note_id = bring_in(services, tmp_path, "Eins.flac")[0]
    assert services.wait_until_done(5)
    assert services.audio_path(note_id).is_file()


def test_unfinished_notes_are_picked_up_after_a_crash(paths: Paths) -> None:
    crashed = Services(paths, FakeBackend())
    library = crashed.library
    write_tone(paths.recordings / "cut.flac", 2)
    interrupted = library.create_note(
        title="Unterbrochen", source="microphone", status="recording", language="de", audio_file="cut.flac"
    )
    write_tone(paths.recordings / "file.flac")
    waiting = library.create_note(title="Wartend", source="file", status="processing", audio_file="file.flac")
    gone = library.create_note(title="Weg", source="file", status="processing", audio_file="gone.flac")
    library.close()
    leftover = paths.home / "incoming" / "half.upload"
    leftover.parent.mkdir(exist_ok=True)
    leftover.write_bytes(b"half")
    backend = FakeBackend()
    services = Services(paths, backend)
    services.start()
    assert services.wait_until_done(5)
    assert services.library.note(interrupted["id"])["status"] == "ready"
    assert services.library.note(waiting["id"])["status"] == "ready"
    lost = services.library.note(gone["id"])
    assert (lost["status"], lost["error_code"]) == ("failed", "no_audio")
    assert backend.analysed[0]["language"] == "de"
    assert not leftover.exists()
    services.close()


def test_a_recording_that_was_cut_off_mid_write_is_rescued(paths: Paths) -> None:
    write_tone(paths.recordings / "whole.flac", 8)
    data = (paths.recordings / "whole.flac").read_bytes()
    (paths.recordings / "cut.flac").write_bytes(data[: len(data) * 2 // 3])
    services = Services(paths, FakeBackend())
    note = services.library.create_note(
        title="Akku leer", source="microphone", status="recording", audio_file="cut.flac"
    )
    services.start()
    assert services.wait_until_done(5)
    assert services.library.note(note["id"])["status"] == "ready"
    services.close()


def test_an_empty_recording_says_so(services: Services, backend: FakeBackend) -> None:
    services.recorder.start()
    note_id = services.recorder.stop()["id"]
    assert services.wait_until_done(5)
    note = services.library.note(note_id)
    assert (note["status"], note["error_code"]) == ("failed", "no_speech")
    assert backend.analysed == []


def test_deleted_notes_are_purged_after_thirty_days(services: Services) -> None:
    old, recent = add_note(services, title="Alt"), add_note(services, title="Frisch")
    for note_id in (old, recent):
        services.delete_note(note_id)
    with services.library.database.write() as connection:
        long_ago = timestamp(datetime.now(UTC) - timedelta(days=31))
        connection.execute("UPDATE notes SET deleted_at = ? WHERE id = ?", (long_ago, old))
    services.purge()
    assert names(services.library.list_notes(deleted=True)) == ["Frisch"]
    assert [path.name for path in services.paths.recordings.iterdir()] == ["Frisch.flac"]


def test_a_deleted_note_is_skipped_and_continues_when_restored(
    services: Services, backend: FakeBackend, tmp_path: Path
) -> None:
    backend.gate.clear()
    first, second = bring_in(services, tmp_path, "Eins.flac", "Zwei.flac")
    wait_for(lambda: backend.analysed)
    services.delete_note(second)
    backend.gate.set()
    assert services.wait_until_done(5)
    assert [options["note"]["id"] for options in backend.analysed] == [first]
    services.restore_note(second)
    assert services.wait_until_done(5)
    assert services.library.note(second)["status"] == "ready"


def test_a_busy_note_cannot_be_transcribed_twice(
    services: Services, backend: FakeBackend, tmp_path: Path
) -> None:
    backend.gate.clear()
    note_id = bring_in(services, tmp_path, "Eins.flac")[0]
    for action in (services.retranscribe, lambda i: export_note(services.library, i, "txt")):
        with pytest.raises(Conflict) as refused:
            action(note_id)
        assert refused.value.code == "note_busy"


def test_nothing_starts_without_the_speech_model(
    services: Services, backend: FakeBackend, tmp_path: Path
) -> None:
    backend.missing = Conflict("Parakeet is not downloaded yet.", "models_missing")
    for action in (services.recorder.start, lambda: bring_in(services, tmp_path, "Eins.flac")):
        with pytest.raises(Conflict) as refused:
            action()
        assert refused.value.code == "models_missing"
    assert services.library.list_notes() == []


def test_insights_are_stored_and_announced(services: Services) -> None:
    note_id = add_note(services)
    listener = services.bus.listen()
    services.request_insights(note_id)
    assert services.wait_until_done(5)
    assert services.library.note(note_id)["insights"]["key_points"] == ["Licht"]
    events = []
    while event := listener.next(0):
        events.append(event)
    assert [name for name, _ in events] == ["insights.progress", "insights.progress", "insights.ready"]
    assert events[-1][1]["insights"]["summary"] == "Kurz."


def test_insights_make_way_for_a_recording_and_run_again(services: Services, backend: FakeBackend) -> None:
    note_id = add_note(services)
    backend.summary_error = Preempted()
    services.request_insights(note_id)
    wait_for(lambda: services.library.note(note_id)["insights"])


def test_failed_insights_leave_the_note_alone(services: Services, backend: FakeBackend) -> None:
    note_id = add_note(services)
    listener = services.bus.listen()
    backend.summary_error = RuntimeError("no memory")
    services.request_insights(note_id)
    assert services.wait_until_done(5)
    assert services.library.note(note_id)["status"] == "ready"
    last = None
    while event := listener.next(0):
        last = event
    assert last[0] == "insights.failed"
    assert last[1]["code"] == "failed"
    assert "no memory" in last[1]["message"]


def test_models_are_released_after_a_quiet_while(paths: Paths, tmp_path: Path) -> None:
    backend = FakeBackend()
    services = Services(paths, backend, idle_seconds=0.05)
    services.start()
    wait_for(lambda: backend.released == 1)
    bring_in(services, tmp_path, "Eins.flac")
    wait_for(lambda: backend.released == 2)
    services.recorder.start()
    services.wait_until_done(0.2)
    assert backend.released == 2
    services.close()


def test_folder_export_contains_subfolders_and_unique_names(services: Services) -> None:
    school = services.library.create_folder("Schule: 12/1")["id"]
    biology = services.library.create_folder("Bio", school)["id"]
    for folder in (school, school, biology):
        services.library.update_note(add_note(services, title="Stunde"), {"folder_id": folder})
    archive, name = export_folder(services.library, school, "txt")
    assert name == "Schule- 12-1.zip"
    with zipfile.ZipFile(archive) as bundle:
        entries = bundle.namelist()
        assert sorted(entries) == ["Bio/Stunde.txt", "Stunde (2).txt", "Stunde.txt"]
        assert "Fotosynthese" in bundle.read("Stunde.txt").decode()


def test_an_empty_folder_has_nothing_to_export(services: Services) -> None:
    folder = services.library.create_folder("Leer")["id"]
    with pytest.raises(Conflict) as refused:
        export_folder(services.library, folder, "pdf")
    assert refused.value.code == "empty_folder"


def test_saved_voices_reach_the_pipeline(services: Services, backend: FakeBackend, tmp_path: Path) -> None:
    note = services.library.note(add_note(services))
    speaker = note["speakers"][0]
    services.library.update_speaker(note["id"], speaker["id"], {"color": 4})
    services.library.remember_speaker(note["id"], speaker["id"], "Frau Lindner")
    services.library.add_vocabulary("rubisko", "RuBisCO")
    bring_in(services, tmp_path, "Eins.flac")
    assert services.wait_until_done(5)
    options = backend.analysed[0]
    assert [(voice.name, voice.color) for voice in options["voices"]] == [("Frau Lindner", 4)]
    assert options["vocabulary"] == [("rubisko", "RuBisCO")]
    assert LESSON.language == "de"


def fail_with(services: Services, backend: FakeBackend, folder: Path, error: Exception) -> dict:
    backend.error = error
    note_id = bring_in(services, folder, "Eins.flac")[0]
    assert services.wait_until_done(5)
    return services.library.note(note_id)


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (OSError(errno.ENOSPC, "No space left on device"), "disk_full"),
        (DiskFull("full"), "disk_full"),
        (DamagedAudio("broken"), "damaged"),
        (NoAudio("silent film"), "no_audio"),
        (NoSpeech("rain"), "no_speech"),
        (ModelMissing("not here"), "models_missing"),
        (VoiceNotesError("odd"), "failed"),
        (RuntimeError("no memory"), "failed"),
    ],
)
def test_failures_carry_a_code_the_interface_can_translate(
    services: Services, backend: FakeBackend, tmp_path: Path, error: Exception, code: str
) -> None:
    note = fail_with(services, backend, tmp_path, error)
    assert (note["status"], note["error_code"]) == ("failed", code)
    backend.error = None
    services.retranscribe(note["id"])
    assert services.wait_until_done(5)
    again = services.library.note(note["id"])
    assert (again["status"], again["error"], again["error_code"]) == ("ready", None, None)


def test_a_file_without_speech_says_so_and_keeps_its_audio(
    services: Services, backend: FakeBackend, tmp_path: Path
) -> None:
    services.library.update_settings({"keep_audio": False})
    backend.analysis = analysis_of(duration=1.0)
    note_id = bring_in(services, tmp_path, "Regen.flac")[0]
    assert services.wait_until_done(5)
    note = services.library.note(note_id)
    assert (note["status"], note["error_code"], note["duration"]) == ("failed", "no_speech", 1.0)
    assert note["has_audio"] is True


def test_a_note_that_crashes_the_program_is_not_tried_forever(paths: Paths) -> None:
    write_tone(paths.recordings / "bomb.flac")
    library = Library(paths.database)
    note_id = library.create_note(title="Bombe", source="file", status="processing", audio_file="bomb.flac")[
        "id"
    ]
    library.count_attempt(note_id)
    library.count_attempt(note_id)
    library.close()
    backend = FakeBackend()
    services = Services(paths, backend)
    services.start()
    assert services.wait_until_done(5)
    assert services.library.note(note_id)["error_code"] == "interrupted"
    assert backend.analysed == []
    services.retranscribe(note_id)
    assert services.wait_until_done(5)
    assert services.library.note(note_id)["status"] == "ready"
    services.close()


def test_quitting_while_transcribing_does_not_count_as_a_crash(paths: Paths, tmp_path: Path) -> None:
    for _ in range(3):
        backend = FakeBackend()
        backend.gate.clear()
        services = Services(paths, backend)
        services.start()
        if not services.library.list_notes():
            bring_in(services, tmp_path, "Eins.flac")
        wait_for(lambda backend=backend: backend.analysed)
        monkey = threading.Timer(0.05, backend.gate.set)
        backend.error = RuntimeError("stopped")
        monkey.start()
        services.close()
    last = Services(paths, FakeBackend())
    last.start()
    assert last.wait_until_done(5)
    assert last.library.list_notes()[0]["status"] == "ready"
    last.close()


def test_undoing_a_deletion_does_not_start_a_second_transcription(
    services: Services, backend: FakeBackend, tmp_path: Path
) -> None:
    backend.gate.clear()
    note_id = bring_in(services, tmp_path, "Eins.flac")[0]
    wait_for(lambda: backend.analysed)
    services.delete_note(note_id)
    services.restore_note(note_id)
    backend.gate.set()
    wait_for(lambda: services.library.note(note_id)["status"] == "ready")
    segment = services.library.note(note_id)["segments"][0]
    services.library.update_segment(segment["id"], {"text": "Von Hand."})
    assert services.wait_until_done(5)
    assert services.library.note(note_id)["segments"][0]["text"] == "Von Hand."
    assert len(backend.analysed) == 1


def test_a_failed_second_pass_keeps_the_text(services: Services, backend: FakeBackend) -> None:
    folder = services.library.create_folder("Bio")["id"]
    note_id = add_note(services)
    services.library.update_note(note_id, {"folder_id": folder})
    backend.error = OSError(errno.ENOSPC, "No space left on device")
    services.retranscribe(note_id)
    assert services.wait_until_done(5)
    note = services.library.note(note_id)
    assert (note["status"], note["error_code"], len(note["segments"])) == ("ready", "disk_full", 3)
    archive, _ = export_folder(services.library, folder, "txt")
    with zipfile.ZipFile(archive) as bundle:
        assert bundle.namelist() == ["Biologie.txt"]
    backend.error = None
    services.retranscribe(note_id)
    assert services.wait_until_done(5)
    assert services.library.note(note_id)["error_code"] is None


def test_a_note_without_text_is_no_export(services: Services, backend: FakeBackend, tmp_path: Path) -> None:
    note = fail_with(services, backend, tmp_path, RuntimeError("no memory"))
    with pytest.raises(Conflict) as refused:
        export_note(services.library, note["id"], "txt")
    assert refused.value.code == "no_text"


def test_audio_that_cannot_be_converted_does_not_fail_the_note(
    services: Services, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(self: object, samples: object) -> None:
        raise DiskFull("full")

    source = write_tone(tmp_path / "source.flac")
    monkeypatch.setattr("voicenotes.services.desk.RecordingWriter.write", fail)
    note_id = services.import_files([Upload(source, "Vorlesung.mkv")])[0]["id"]
    assert services.wait_until_done(5)
    note = services.library.note(note_id)
    assert (note["status"], note["error_code"], len(note["segments"])) == ("ready", None, 3)
    assert [path.suffix for path in services.paths.recordings.iterdir()] == [".mkv"]


def test_a_library_that_cannot_be_written_still_reports_the_failure(
    services: Services, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def locked(*_: object, **__: object) -> None:
        raise sqlite3.OperationalError("database is locked")

    listener = services.bus.listen()
    monkeypatch.setattr(services.library, "count_attempt", locked)
    monkeypatch.setattr(services.library, "fail_note", locked)
    note_id = bring_in(services, tmp_path, "Eins.flac")[0]
    assert services.wait_until_done(5)
    told = []
    while event := listener.next(0):
        told.append(event[1])
    assert (told[-1]["id"], told[-1]["status"], told[-1]["error_code"]) == (note_id, "failed", "failed")
    assert services.library.note(note_id)["status"] == "processing"


def test_a_note_restored_during_the_purge_survives(
    services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    note_id = add_note(services)
    services.delete_note(note_id)
    with services.library.database.write() as connection:
        connection.execute("UPDATE notes SET deleted_at = '2020-01-01T00:00:00.000Z'")
    find = services.library.deleted_before

    def slowly(moment: datetime) -> list[int]:
        found = find(moment)
        services.restore_note(note_id)
        return found

    monkeypatch.setattr(services.library, "deleted_before", slowly)
    services.purge()
    assert services.library.note(note_id)["status"] == "ready"
    assert services.audio_path(note_id).is_file()


def test_a_failed_second_pass_keeps_the_language(services: Services, backend: FakeBackend) -> None:
    note_id = add_note(services)
    backend.error = RuntimeError("no memory")
    services.retranscribe(note_id, "en")
    assert services.library.note(note_id)["language"] == "de"
    assert services.wait_until_done(5)
    assert services.library.note(note_id)["language"] == "de"
    assert backend.analysed[-1]["language"] == "en"


def test_a_new_transcription_asks_for_the_same_language_after_a_restart(paths: Paths) -> None:
    services = Services(paths, FakeBackend())
    note_id = add_note(services)
    services.library.begin_again(note_id, language="en", discard_edits=False)
    services.library.close()
    backend = FakeBackend()
    services = Services(paths, backend)
    services.start()
    assert services.wait_until_done(5)
    assert backend.analysed[0]["language"] == "en"
    services.close()


def encoded(path: Path, codec: str, layout: str = "mono", rate: int = 48_000) -> Path:
    with av.open(str(path), "w") as container:
        stream = container.add_stream(codec, rate=rate, layout=layout)
        resampler = av.AudioResampler(
            stream.codec_context.format, layout, rate, stream.codec_context.frame_size or None
        )
        frame = av.AudioFrame.from_ndarray(np.full((1, rate), 0.1, dtype=np.float32), "flt", "mono")
        frame.sample_rate = rate
        for part in [*resampler.resample(frame), *resampler.resample(None)]:
            container.mux(stream.encode(part))
        container.mux(stream.encode(None))
    return path


@pytest.mark.parametrize(
    ("name", "codec", "plays"),
    [
        ("a.m4a", "aac", True),
        ("a.m4a", "alac", False),
        ("a.wav", "pcm_s16le", True),
        ("a.wav", "pcm_f32le", True),
        ("a.wav", "adpcm_ima_wav", False),
        ("a.wav", "adpcm_ms", False),
        ("a.flac", "flac", True),
        ("a.ogg", "libopus", True),
        ("a.webm", "libopus", True),
        ("a.aac", "aac", False),
        ("a.mov", "aac", False),
    ],
)
def test_only_codecs_browsers_can_play_stay_as_they_are(
    tmp_path: Path, name: str, codec: str, plays: bool
) -> None:
    assert plays_in_browsers(encoded(tmp_path / name, codec)) is plays


def test_a_wrong_ending_does_not_hide_the_format(tmp_path: Path) -> None:
    disguised = encoded(tmp_path / "a.wav", "pcm_s16le").rename(tmp_path / "a.mp3")
    assert plays_in_browsers(disguised) is False


def test_a_lossless_voice_memo_becomes_playable(services: Services, tmp_path: Path) -> None:
    memo = encoded(tmp_path / "memo.m4a", "alac")
    note_id = services.import_files([Upload(memo, "Sprachmemo.m4a")])[0]["id"]
    assert services.wait_until_done(5)
    assert services.library.note(note_id)["error_code"] is None
    assert services.audio_path(note_id).suffix == ".flac"
    assert plays_in_browsers(services.audio_path(note_id))
    assert len(list(services.paths.recordings.iterdir())) == 1


def test_open_jobs_can_be_asked_for(services: Services, backend: FakeBackend, tmp_path: Path) -> None:
    summarised = add_note(services)
    backend.gate.clear()
    first, second = bring_in(services, tmp_path, "Eins.flac", "Zwei.flac")
    services.request_insights(summarised)
    wait_for(lambda: backend.analysed)
    assert services.jobs() == [
        {"note_id": first, "kind": "transcription", "stage": "listen", "progress": 0.5},
        {"note_id": second, "kind": "transcription", "stage": None, "progress": 0.0},
        {"note_id": summarised, "kind": "insights", "stage": None, "progress": 0.0},
    ]
    backend.gate.set()
    assert services.wait_until_done(5)
    assert services.jobs() == []


def test_a_running_summary_reports_its_progress(
    services: Services, backend: FakeBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    note_id = add_note(services)
    seen: list[list[dict]] = []

    def summarise(note: dict, on_progress: Callable[[float], None]) -> dict:
        on_progress(0.25)
        seen.append(services.jobs())
        raise RuntimeError("enough")

    monkeypatch.setattr(backend, "summarise", summarise)
    services.request_insights(note_id)
    assert services.wait_until_done(5)
    assert seen == [[{"note_id": note_id, "kind": "insights", "stage": None, "progress": 0.25}]]


def test_a_voice_print_of_an_older_model_is_not_remembered(services: Services, backend: FakeBackend) -> None:
    current, old = add_note(services, title="Neu"), add_note(services, title="Alt")
    services.library.save_analysis(old, LESSON, encoder="older-voices")
    speaker = {note_id: services.library.note(note_id)["speakers"][0]["id"] for note_id in (current, old)}
    services.remember_speaker(current, speaker[current], "Frau Post")
    for name in ("Frau Post", "Neu"):
        with pytest.raises(Conflict) as refused:
            services.remember_speaker(old, speaker[old], name)
        assert refused.value.code == "no_voice_print"
    known = services.library.known_voices(backend.encoder_name)
    assert [voice.name for voice in known] == ["Frau Post"]
    assert len(services.library.list_voices()) == 1
    services.retranscribe(old)
    assert services.wait_until_done(5)
    services.remember_speaker(old, services.library.note(old)["speakers"][0]["id"], "Frau Post")
