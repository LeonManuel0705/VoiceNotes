from __future__ import annotations

import re
import sqlite3
import threading
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from conftest import LESSON, analysis_of, names, spoken

from voicenotes.config import Paths
from voicenotes.store import Conflict, Invalid, Library, LibraryError, NotFound, database
from voicenotes.store.schema import MIGRATIONS

COUNTED = ("notes", "segments", "speakers")


def make(library: Library, title: str = "Biologie", analysis=LESSON, **options) -> int:
    note = library.create_note(title=title, source="file", status="processing", **options)
    library.save_analysis(note["id"], analysis, encoder="fake-voices", levels=[0.5] * 72)
    return note["id"]


def test_note_carries_everything_the_interface_needs(library: Library) -> None:
    note = library.note(make(library))
    assert note["status"] == "ready"
    assert note["language"] == "de"
    assert note["duration"] == 30.0
    assert note["preview"].startswith("Heute geht es um die Fotosynthese")
    assert [speaker["position"] for speaker in note["speakers"]] == [1, 2]
    assert [speaker["label"] for speaker in note["speakers"]] == [None, None]
    assert [speaker["seconds"] for speaker in note["speakers"]] == [8.0, 2.0]
    assert note["segments"][1]["speaker_id"] == note["speakers"][1]["id"]
    assert note["segments"][1]["words"][0] == [5.0, 5.5, "Brauchen"]
    assert note["insights"] is None


def test_signature_follows_the_segments(library: Library) -> None:
    note_id = make(library)
    first, second = (speaker["id"] for speaker in library.note(note_id)["speakers"])
    signature = library.note_summary(note_id)["signature"]
    assert len(signature) == 72
    assert signature[0] == [first, 0.5]
    assert signature[14] == [second, 0.5]
    assert signature[60] == [None, 0.5]
    library.merge_speakers(note_id, second, first)
    assert library.note_summary(note_id)["signature"][14] == [first, 0.5]


def test_signature_stays_empty_until_the_note_is_ready(library: Library) -> None:
    note_id = make(library)
    library.set_status(note_id, "processing")
    assert library.list_notes()[0]["signature"] == []


def test_deleting_a_folder_keeps_its_notes_and_subfolders(library: Library) -> None:
    school = library.create_folder("Schule")["id"]
    biology = library.create_folder("Biologie", school)["id"]
    genetics = library.create_folder("Genetik", biology)["id"]
    note_id = make(library, folder_id=biology)
    library.delete_folder(biology)
    assert library.note(note_id)["folder_id"] == school
    assert library.folder(genetics)["parent_id"] == school
    library.delete_folder(school)
    assert library.note(note_id)["folder_id"] is None


def test_foreign_keys_are_enforced_on_every_connection(library: Library) -> None:
    connections = []
    for _ in range(3):
        context = library.database.read()
        connections.append((context, context.__enter__()))
    assert all(connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1 for _, connection in connections)
    for context, _ in connections:
        context.__exit__(None, None, None)
    with pytest.raises(sqlite3.IntegrityError), library.database.write() as connection:
        connection.execute("UPDATE notes SET folder_id = 99")
        connection.execute(
            "INSERT INTO speakers (note_id, position, color) VALUES (12345, 1, 0)",
        )


def test_erasing_a_note_leaves_nothing_behind(library: Library) -> None:
    note_id = make(library)
    library.update_note(note_id, {"tags": ["Klausur"]})
    library.save_insights(
        library.note(note_id), {"summary": "", "key_points": [], "tasks": [], "topics": [], "model": "m"}
    )
    library.erase_note(note_id)
    with library.database.read() as connection:
        for table in ("notes", "speakers", "segments", "note_tags", "tags", "insights", "note_search"):
            assert connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0, table
        assert not connection.execute(
            "SELECT rowid FROM segment_search WHERE segment_search MATCH 'fotosynthese'"
        ).fetchall()


def test_a_folder_cannot_move_into_its_own_child(library: Library) -> None:
    parent = library.create_folder("Oben")["id"]
    child = library.create_folder("Unten", parent)["id"]
    with pytest.raises(Invalid):
        library.update_folder(parent, {"parent_id": child})
    with pytest.raises(Invalid):
        library.update_folder(parent, {"parent_id": parent})


def test_tags_ignore_case_and_disappear_when_unused(library: Library) -> None:
    first, second = make(library), make(library, "Physik")
    library.update_note(first, {"tags": ["#Übung", "übung", " Klausur  2 "]})
    library.update_note(second, {"tags": ["ÜBUNG"]})
    assert library.note(first)["tags"] == ["Klausur 2", "Übung"]
    assert library.list_tags() == [{"name": "Klausur 2", "notes": 1}, {"name": "Übung", "notes": 2}]
    assert names(library.list_notes(tag="übung")) == ["Physik", "Biologie"]
    library.update_note(first, {"tags": []})
    library.delete_note(second)
    assert library.list_tags() == []
    assert library.list_notes(tag="nie gesehen") == []


def test_deleted_notes_are_gone_until_restored(library: Library) -> None:
    note_id = make(library, folder_id=library.create_folder("Bio")["id"])
    library.delete_note(note_id)
    assert library.list_notes() == []
    assert names(library.list_notes(deleted=True)) == ["Biologie"]
    assert library.list_folders()[0]["notes"] == 0
    for action in (library.note, library.delete_note, lambda i: library.update_note(i, {"title": "x"})):
        with pytest.raises(NotFound):
            action(note_id)
    library.restore_note(note_id)
    assert library.list_folders()[0]["notes"] == 1


def test_edited_text_keeps_word_times_and_can_be_reverted(library: Library) -> None:
    segment = library.note(make(library))["segments"][2]
    edited = library.update_segment(
        segment["id"], {"text": "Ja, ohne Sonnenlicht entsteht wirklich kein Sauerstoff."}
    )
    assert edited["edited"] is True
    assert edited["original"] == segment["text"]
    assert [word[2] for word in edited["words"]] == edited["text"].split()
    assert edited["words"][0] == segment["words"][0]
    assert edited["words"][-1] == segment["words"][-1]
    starts = [word[0] for word in edited["words"]]
    assert starts == sorted(starts)
    reverted = library.revert_segment(segment["id"])
    assert reverted == segment


def test_typing_the_original_again_is_no_edit(library: Library) -> None:
    segment = library.note(make(library))["segments"][0]
    library.update_segment(segment["id"], {"text": "Etwas anderes"})
    assert library.update_segment(segment["id"], {"text": f"  {segment['text']} "})["edited"] is False


def test_text_of_a_running_transcription_cannot_be_edited(library: Library) -> None:
    note_id = make(library)
    segment_id = library.note(note_id)["segments"][0]["id"]
    library.set_status(note_id, "processing")
    with pytest.raises(Conflict) as refused:
        library.update_segment(segment_id, {"text": "Neu"})
    assert refused.value.code == "note_busy"


def test_segments_only_accept_speakers_of_their_note(library: Library) -> None:
    first, second = library.note(make(library)), library.note(make(library, "Physik"))
    segment_id = first["segments"][0]["id"]
    with pytest.raises(NotFound):
        library.update_segment(segment_id, {"speaker_id": second["speakers"][0]["id"]})
    moved = library.update_segment(segment_id, {"speaker_id": first["speakers"][1]["id"]})
    assert moved["speaker_id"] == first["speakers"][1]["id"]
    assert [speaker["seconds"] for speaker in library.note_speakers(first["id"])] == [4.0, 6.0]
    assert library.update_segment(segment_id, {"speaker_id": None})["speaker_id"] is None


def test_preview_leaves_hidden_speakers_out(library: Library) -> None:
    note_id = make(library)
    teacher = library.note(note_id)["speakers"][0]["id"]
    library.update_speaker(note_id, teacher, {"hidden": True})
    assert library.list_notes()[0]["preview"] == "Brauchen Pflanzen dafür Licht?"


def test_listing_does_not_query_per_note(library: Library, monkeypatch: pytest.MonkeyPatch) -> None:
    def count_statements() -> int:
        statements: list[str] = []
        with library.database.read() as connection:
            connection.set_trace_callback(statements.append)
        library.list_notes(query="sauerstoff")
        with library.database.read() as connection:
            connection.set_trace_callback(None)
        return len([statement for statement in statements if statement.startswith(("SELECT", "WITH"))])

    make(library)
    with_one = count_statements()
    for number in range(20):
        make(library, f"Stunde {number}")
    assert count_statements() == with_one > 2


def test_newest_notes_come_first(library: Library) -> None:
    now = datetime.now(UTC)
    make(library, "alt", created_at=now - timedelta(days=3))
    make(library, "neu", created_at=now)
    make(library, "mittel", created_at=now - timedelta(days=1))
    assert names(library.list_notes()) == ["neu", "mittel", "alt"]


def test_many_threads_can_write_and_read_at_once(library: Library) -> None:
    note_id = make(library)
    failures: list[Exception] = []

    def work(number: int) -> None:
        try:
            for step in range(8):
                library.update_note(note_id, {"title": f"{number} {step}", "tags": [f"t{number}"]})
                make(library, f"note {number} {step}")
                library.list_notes(query="licht")
        except Exception as error:
            failures.append(error)

    threads = [threading.Thread(target=work, args=(number,)) for number in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert failures == []
    assert len(library.list_notes()) == 49


def test_a_failed_write_changes_nothing(library: Library) -> None:
    note_id = make(library)
    with pytest.raises(NotFound):
        library.update_note(note_id, {"title": "Neu", "folder_id": 99})
    assert library.note(note_id)["title"] == "Biologie"


def test_library_of_a_newer_version_is_refused(library: Library) -> None:
    with library.database.write() as connection:
        connection.execute("PRAGMA user_version = 99")
    with pytest.raises(LibraryError) as refused:
        Library(library.database.path)
    assert refused.value.code == "library_too_new"


def test_reopening_keeps_the_library(library: Library) -> None:
    make(library)
    again = Library(library.database.path)
    assert names(again.list_notes(query="fotosynthese")) == ["Biologie"]
    again.close()


def test_a_note_without_speech_is_ready_and_empty(library: Library) -> None:
    note = library.note(make(library, analysis=analysis_of(duration=4.0)))
    assert (note["status"], note["segments"], note["speakers"], note["preview"]) == ("ready", [], [], "")


def test_words_of_nobody_known_are_hidden_as_soon_as_somebody_is(library: Library) -> None:
    lesson = analysis_of(spoken(0, 1, "Hallo", None), spoken(1, 2, "Ja", 0), spoken(2, 3, "Nein", 1))
    note_id = make(library, analysis=lesson)
    assert library.note_summary(note_id)["preview"] == "Hallo Ja Nein"
    library.focus_speaker(note_id, library.note(note_id)["speakers"][0]["id"], True)
    assert library.note_summary(note_id)["preview"] == "Ja"
    library.focus_speaker(note_id, library.note(note_id)["speakers"][0]["id"], False)
    assert library.note_summary(note_id)["preview"] == "Hallo Ja Nein"


def test_a_note_without_any_speaker_shows_everything(library: Library) -> None:
    note_id = make(library, analysis=analysis_of(spoken(0, 1, "Hallo", None), spoken(1, 2, "Ja", None)))
    assert library.note_summary(note_id)["preview"] == "Hallo Ja"


def test_settings_have_defaults_and_refuse_nonsense(library: Library) -> None:
    assert library.settings()["keep_audio"] is True
    assert library.update_settings({"theme": "dark", "device": "USB Mic"})["theme"] == "dark"
    for wrong in (
        {"theme": "blue"},
        {"keep_audio": 1},
        {"device": 3},
        {"device": ""},
        {"device_id": 3},
        {"speech_language": "../x"},
        {"x": 1},
    ):
        with pytest.raises(Invalid):
            library.update_settings(wrong)
    assert library.settings()["device"] == "USB Mic"


def test_vocabulary_replaces_an_entry_that_was_heard_the_same(library: Library) -> None:
    library.add_vocabulary("rubisko", "Rubisco")
    library.add_vocabulary("Rubisko", "RuBisCO")
    assert [(entry["heard"], entry["written"]) for entry in library.list_vocabulary()] == [
        ("Rubisko", "RuBisCO")
    ]


def test_a_damaged_library_is_named(tmp_path: Path) -> None:
    broken = tmp_path / "library.db"
    broken.write_bytes(b"this was a library once, but not any more " * 200)
    with pytest.raises(LibraryError) as refused:
        Library(broken)
    assert refused.value.code == "library_damaged"
    assert broken.read_bytes().startswith(b"this was a library once")


def test_what_was_changed_by_hand_is_only_replaced_on_purpose(library: Library) -> None:
    def edit(note: dict) -> None:
        library.update_segment(note["segments"][0]["id"], {"text": "Von Hand."})

    def reassign(note: dict) -> None:
        library.update_segment(note["segments"][0]["id"], {"speaker_id": note["speakers"][1]["id"]})

    def merge(note: dict) -> None:
        library.merge_speakers(note["id"], note["speakers"][1]["id"], note["speakers"][0]["id"])

    for change in (edit, reassign, merge):
        note_id = library.create_note(title="Bio", source="file", status="processing")["id"]
        library.save_analysis(note_id, LESSON)
        change(library.note(note_id))
        with pytest.raises(Conflict) as refused:
            library.begin_again(note_id, language="de", discard_edits=False)
        assert refused.value.code == "has_edits"
        assert library.note(note_id)["status"] == "ready"
        assert library.begin_again(note_id, language="de", discard_edits=True)["status"] == "processing"
        library.save_analysis(note_id, LESSON)
        library.begin_again(note_id, language="de", discard_edits=False)


def test_taking_an_edit_back_leaves_nothing_to_lose(library: Library) -> None:
    note_id = library.create_note(title="Bio", source="file", status="processing")["id"]
    library.save_analysis(note_id, LESSON)
    segment = library.note(note_id)["segments"][0]
    library.update_segment(segment["id"], {"text": "Von Hand.", "speaker_id": segment["speaker_id"]})
    library.revert_segment(segment["id"])
    assert library.begin_again(note_id, language=None, discard_edits=False)["status"] == "processing"


def test_purged_words_are_gone_from_the_file(paths: Paths) -> None:
    library = Library(paths.database)
    kept = library.create_note(title="Bleibt", source="file", status="processing")["id"]
    library.save_analysis(kept, LESSON)
    note_id = library.create_note(title="Geheimtitel", source="file", status="processing")["id"]
    library.save_analysis(note_id, analysis_of(spoken(0.0, 4.0, "Geheimniskrämerei bleibt unter uns.")))
    library.update_segment(library.note(note_id)["segments"][0]["id"], {"text": "Hausdurchsuchung"})
    library.delete_note(note_id)
    library.purge_note(note_id, datetime.now(UTC) + timedelta(seconds=1), lambda name: None)
    library.database.scrub()
    written = b"".join(path.read_bytes() for path in paths.home.glob("library.db*")).lower()
    for word in ("geheimniskr", "geheimtitel", "hausdurchsuchung", "geheimniskramerei"):
        assert word.encode() not in written
    assert b"fotosynthese" in written
    library.close()


def test_an_update_keeps_a_copy_and_every_link(paths: Paths, monkeypatch: pytest.MonkeyPatch) -> None:
    library = Library(paths.database)
    note_id = library.create_note(title="Bio", source="file", status="processing")["id"]
    library.save_analysis(note_id, LESSON)
    library.close()
    table = re.search(r"CREATE TABLE notes \(.*?\n\);", MIGRATIONS[0], re.DOTALL).group(0)
    rebuild = (
        table.replace("TABLE notes", "TABLE notes_new")
        + "\nINSERT INTO notes_new SELECT * FROM notes;\nDROP VIEW searchable_titles;\nDROP TABLE notes;\n"
        "ALTER TABLE notes_new RENAME TO notes;\n"
    )
    copy = paths.home / "library.version-1.db"
    monkeypatch.setattr(database, "MIGRATIONS", (*MIGRATIONS, "DELETE FROM notes;\n"))
    with pytest.raises(LibraryError, match="Nothing was changed"):
        Library(paths.database)
    assert version_and_counts(paths.database) == version_and_counts(copy) == (1, 1, 3, 2)
    monkeypatch.setattr(database, "MIGRATIONS", (*MIGRATIONS, rebuild))
    library = Library(paths.database)
    assert version_and_counts(paths.database) == (2, 1, 3, 2)
    assert version_and_counts(copy) == (1, 1, 3, 2)
    library.database.forget_copies(datetime.now(UTC) - timedelta(days=30))
    assert copy.exists()
    library.database.forget_copies(datetime.now(UTC) + timedelta(seconds=5))
    assert not copy.exists()
    library.close()


def version_and_counts(path: Path) -> tuple[int, ...]:
    with closing(sqlite3.connect(path)) as connection:
        questions = ["PRAGMA user_version", *(f"SELECT count(*) FROM {name}" for name in COUNTED)]
        return tuple(connection.execute(question).fetchone()[0] for question in questions)
