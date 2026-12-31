from __future__ import annotations

from collections.abc import Callable

import pytest
from conftest import LESSON

from voicenotes.services.exports import export_note
from voicenotes.store import Library

SUMMARY = {"summary": "Pflanzen brauchen Licht.", "key_points": [], "tasks": [], "topics": [], "model": "m"}
SECRET = "Pflanzen brauchen Licht"


@pytest.fixture
def note(library: Library) -> dict:
    note_id = library.create_note(title="Biologie", source="file", status="processing")["id"]
    library.save_analysis(note_id, LESSON, encoder="fake-voices")
    library.save_insights(library.note(note_id), SUMMARY)
    return library.note(note_id)


def hide(library: Library, note: dict) -> None:
    library.update_speaker(note["id"], note["speakers"][1]["id"], {"hidden": True})


def merge(library: Library, note: dict) -> None:
    library.merge_speakers(note["id"], note["speakers"][1]["id"], note["speakers"][0]["id"])


def edit(library: Library, note: dict) -> None:
    library.update_segment(note["segments"][0]["id"], {"text": "Heute geht es um Osmose."})


def name(library: Library, note: dict) -> None:
    library.update_speaker(note["id"], note["speakers"][0]["id"], {"label": "Frau Lindner"})


def reassign(library: Library, note: dict) -> None:
    library.update_segment(note["segments"][0]["id"], {"speaker_id": note["speakers"][1]["id"]})


def retitle(library: Library, note: dict) -> None:
    folder = library.create_folder("Bio")["id"]
    library.update_note(note["id"], {"title": "Neu", "tags": ["Klausur"], "folder_id": folder})


def recolor(library: Library, note: dict) -> None:
    library.update_speaker(note["id"], note["speakers"][0]["id"], {"color": 7})


@pytest.mark.parametrize("change", [hide, merge, edit, name, reassign])
def test_changes_of_the_visible_text_make_a_summary_outdated(
    library: Library, note: dict, change: Callable[[Library, dict], None]
) -> None:
    assert note["insights"]["outdated"] is False
    change(library, note)
    assert library.note(note["id"])["insights"]["outdated"] is True


@pytest.mark.parametrize("change", [retitle, recolor])
def test_other_changes_do_not(library: Library, note: dict, change: Callable[[Library, dict], None]) -> None:
    change(library, note)
    assert library.note(note["id"])["insights"]["outdated"] is False


def test_taking_a_change_back_makes_the_summary_current_again(library: Library, note: dict) -> None:
    hide(library, note)
    library.update_speaker(note["id"], note["speakers"][1]["id"], {"hidden": False})
    edit(library, note)
    library.revert_segment(note["segments"][0]["id"])
    assert library.note(note["id"])["insights"]["outdated"] is False


def exported(
    library: Library, note: dict, export_format: str = "json", *, include_hidden: bool = False
) -> str:
    return export_note(library, note["id"], export_format, include_hidden=include_hidden)[0].decode()


@pytest.mark.parametrize("export_format", ["json", "md", "txt"])
def test_an_export_never_tells_what_a_hidden_speaker_said(
    library: Library, note: dict, export_format: str
) -> None:
    assert SECRET in exported(library, note, export_format)
    hide(library, note)
    assert SECRET not in exported(library, note, export_format)
    assert SECRET in exported(library, note, export_format, include_hidden=True)


def test_words_moved_to_a_hidden_speaker_count_as_hidden(library: Library, note: dict) -> None:
    hide(library, note)
    library.save_insights(library.note(note["id"]), SUMMARY)
    assert SECRET in exported(library, note)
    edit(library, note)
    assert SECRET in exported(library, note)
    reassign(library, note)
    assert SECRET not in exported(library, note)


def test_a_new_transcription_with_hidden_speakers_withholds_the_old_summary(
    library: Library, note: dict
) -> None:
    hide(library, note)
    library.save_insights(library.note(note["id"]), SUMMARY)
    library.save_analysis(note["id"], LESSON, encoder="fake-voices")
    assert SECRET not in exported(library, note)


def test_hiding_somebody_while_the_summary_is_written_is_noticed(library: Library, note: dict) -> None:
    before = library.note(note["id"])
    hide(library, note)
    assert library.save_insights(before, SUMMARY)["outdated"] is True
    assert SECRET not in exported(library, note)


def test_a_task_leads_to_its_sentence_until_the_text_is_replaced(library: Library, note: dict) -> None:
    said = note["segments"][1]
    task = {"text": "Seite 12 lesen", "segment_id": said["id"], "start": said["start"]}
    library.save_insights(note, {**SUMMARY, "tasks": [task]})
    assert library.note(note["id"])["insights"]["tasks"] == [task]
    library.save_analysis(note["id"], LESSON, encoder="fake-voices")
    assert library.note(note["id"])["insights"]["tasks"] == [{**task, "segment_id": None}]
