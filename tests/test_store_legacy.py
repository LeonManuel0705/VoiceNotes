from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

import pytest
from conftest import names

from voicenotes.store import Invalid, Library
from voicenotes.store.legacy import import_legacy

SCHEMA = """
CREATE TABLE folders (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, parent_id INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE notes (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, content TEXT NOT NULL,
    folder_id INTEGER, language TEXT, audio_duration REAL, created_at TIMESTAMP, updated_at TIMESTAMP);
CREATE TABLE tags (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE);
CREATE TABLE note_tags (note_id INTEGER, tag_id INTEGER, PRIMARY KEY (note_id, tag_id));
CREATE VIRTUAL TABLE notes_fts USING fts5(title, content, content='notes', content_rowid='id');
INSERT INTO folders (id, name, parent_id) VALUES (1, 'Schule', NULL), (2, 'Bio', 1), (3, 'Verwaist', 77);
INSERT INTO notes VALUES
    (1, 'Zellen', 'Erster Absatz.

- Zweiter
  -  Punkt', 2, 'de', 61.5, '2026-05-04 07:30:00', '2026-05-05 08:00:00'),
    (2, 'Voice Note - 2026-05-06 09:15', 'Kurz.', 99, NULL, NULL, '2026-05-06 07:15:00', NULL),
    (3, 'Leer', '', NULL, 'de', 0, '2026-05-07 07:15:00', '2026-05-07 07:15:00');
INSERT INTO tags VALUES (1, 'klausur');
INSERT INTO note_tags VALUES (1, 1), (55, 1);
"""


@pytest.fixture
def old_database(tmp_path: Path) -> Path:
    path = tmp_path / "old" / "notes.db"
    path.parent.mkdir()
    connection = sqlite3.connect(path)
    connection.executescript(SCHEMA)
    connection.close()
    return path


def run(library: Library, path: Path):
    return import_legacy(
        library, path, title_for=lambda moment, folder: f"{folder or 'Aufnahme'} {moment:%d.%m.%Y}"
    )


def test_notes_folders_and_tags_move_over(library: Library, old_database: Path) -> None:
    result = run(library, old_database)
    assert (result.notes, result.folders, result.already_there) == (3, 3, 0)
    assert names(library.list_notes()) == ["Leer", "Aufnahme 06.05.2026", "Zellen"]
    note = library.note(library.list_notes(query="zellen")[0]["id"])
    assert [segment["text"] for segment in note["segments"]] == ["Erster Absatz.", "- Zweiter", "- Punkt"]
    assert (note["source"], note["status"], note["duration"]) == ("legacy", "ready", 61.5)
    assert note["created_at"] == "2026-05-04T07:30:00.000Z"
    assert note["tags"] == ["klausur"]
    folders = {folder["name"]: folder for folder in library.list_folders()}
    assert note["folder_id"] == folders["Bio"]["id"]
    assert folders["Bio"]["parent_id"] == folders["Schule"]["id"]
    assert folders["Verwaist"]["parent_id"] is None
    assert library.list_notes(query="kurz")[0]["folder_id"] is None


def test_importing_twice_adds_nothing(library: Library, old_database: Path) -> None:
    run(library, old_database)
    library.delete_note(library.list_notes(query="zellen")[0]["id"])
    result = run(library, old_database.parent)
    assert (result.notes, result.folders, result.already_there) == (0, 0, 3)
    assert len(library.list_notes()) == 2


def test_the_old_file_is_not_touched(library: Library, old_database: Path) -> None:
    before = hashlib.sha256(old_database.read_bytes()).hexdigest()
    run(library, old_database)
    assert hashlib.sha256(old_database.read_bytes()).hexdigest() == before
    assert [path.name for path in old_database.parent.iterdir()] == ["notes.db"]


def test_other_files_are_refused(library: Library, tmp_path: Path) -> None:
    text = tmp_path / "text.db"
    text.write_text("not a database at all, just some text that is long enough to look at")
    other = tmp_path / "other.db"
    connection = sqlite3.connect(other)
    connection.execute("CREATE TABLE notes (id INTEGER)")
    connection.close()
    for path in (text, other, tmp_path / "missing.db", library.database.path):
        with pytest.raises(Invalid):
            run(library, path)
    assert library.list_notes() == []
