from __future__ import annotations

import re
import shutil
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from .database import insert, rows, timestamp
from .errors import Invalid
from .library import Library
from .notes import index_note
from .tags import set_tags

NEEDED_TABLES = {"notes", "folders", "tags", "note_tags"}
NEEDED_COLUMNS = {"title", "content", "audio_duration"}
COMPANIONS = ("-wal", "-journal")
AUTOMATIC_TITLE = re.compile(r"Voice Note - .*")
UNTITLED = "Untitled"


@dataclass(frozen=True, slots=True)
class LegacyImport:
    notes: int
    folders: int
    already_there: int


def import_legacy(
    library: Library, source: Path, *, title_for: Callable[[datetime, str | None], str]
) -> LegacyImport:
    if source.is_dir():
        source = source / "notes.db"
    if not source.is_file():
        raise Invalid(f"There is no file {source}.")
    with TemporaryDirectory() as folder, closing(open_copy(source, Path(folder))) as old:
        old_folders = rows(old, "SELECT id, name, parent_id, created_at FROM folders ORDER BY id")
        old_notes = rows(old, "SELECT * FROM notes ORDER BY id")
        old_tags = rows(
            old,
            "SELECT nt.note_id, t.name FROM note_tags nt JOIN tags t ON t.id = nt.tag_id ORDER BY t.name",
        )
    folder_names = {row["id"]: row["name"] for row in old_folders}
    tags: dict[int, list[str]] = {}
    for row in old_tags:
        tags.setdefault(row["note_id"], []).append(row["name"])
    with library.database.write() as connection:
        folder_ids, created_folders = copy_folders(connection, old_folders)
        known = imported_before(connection)
        added = skipped = 0
        for note in old_notes:
            moment = read_time(note["created_at"])
            lines = split_lines(note["content"] or "")
            if (timestamp(moment), " ".join(lines)) in known:
                skipped += 1
                continue
            title = " ".join((note["title"] or "").split()) or UNTITLED
            if AUTOMATIC_TITLE.fullmatch(title):
                title = title_for(moment, folder_names.get(note["folder_id"]))
            note_id = insert(
                connection,
                "notes",
                title=title,
                folder_id=folder_ids.get(note["folder_id"]),
                status="ready",
                source="legacy",
                language=note["language"] or None,
                duration=note["audio_duration"] or 0.0,
                created_at=timestamp(moment),
                updated_at=timestamp(read_time(note["updated_at"] or note["created_at"])),
            )
            for position, line in enumerate(lines):
                insert(
                    connection,
                    "segments",
                    note_id=note_id,
                    position=position,
                    start=0.0,
                    end=0.0,
                    text=line,
                    original=line,
                )
            set_tags(connection, note_id, tags.get(note["id"], []))
            index_note(connection, note_id)
            added += 1
    return LegacyImport(notes=added, folders=created_folders, already_there=skipped)


def open_copy(source: Path, folder: Path) -> sqlite3.Connection:
    copy = folder / "legacy.db"
    shutil.copyfile(source, copy)
    for ending in COMPANIONS:
        companion = source.with_name(source.name + ending)
        if companion.is_file():
            shutil.copyfile(companion, copy.with_name(copy.name + ending))
    connection = sqlite3.connect(copy)
    connection.row_factory = sqlite3.Row
    try:
        tables = {
            row["name"] for row in rows(connection, "SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        columns = {row["name"] for row in rows(connection, "PRAGMA table_info(notes)")}
    except sqlite3.DatabaseError as error:
        connection.close()
        raise Invalid(f"{source} is not a VoiceNotes database.") from error
    if not tables >= NEEDED_TABLES or not columns >= NEEDED_COLUMNS:
        connection.close()
        raise Invalid(f"{source} is not a database of the first VoiceNotes version.")
    return connection


def copy_folders(
    connection: sqlite3.Connection, old_folders: list[sqlite3.Row]
) -> tuple[dict[int, int], int]:
    existing = {
        (row["name"].casefold(), row["parent_id"]): row["id"]
        for row in rows(connection, "SELECT * FROM folders")
    }
    by_id = {row["id"]: row for row in old_folders}
    new_ids: dict[int, int] = {}
    created = 0

    def copy(folder_id: int, path: tuple[int, ...]) -> int | None:
        nonlocal created
        if folder_id not in by_id or folder_id in path:
            return None
        if folder_id in new_ids:
            return new_ids[folder_id]
        row = by_id[folder_id]
        parent_id = copy(row["parent_id"], (*path, folder_id)) if row["parent_id"] else None
        name = " ".join((row["name"] or "").split()) or UNTITLED
        key = (name.casefold(), parent_id)
        if key not in existing:
            existing[key] = insert(
                connection,
                "folders",
                name=name,
                parent_id=parent_id,
                created_at=timestamp(read_time(row["created_at"])),
            )
            created += 1
        new_ids[folder_id] = existing[key]
        return existing[key]

    for row in old_folders:
        copy(row["id"], ())
    return new_ids, created


def imported_before(connection: sqlite3.Connection) -> set[tuple[str, str]]:
    texts: dict[int, tuple[str, list[str]]] = {}
    for row in rows(
        connection,
        "SELECT n.id, n.created_at, s.original FROM notes n LEFT JOIN segments s ON s.note_id = n.id "
        "WHERE n.source = 'legacy' ORDER BY n.id, s.position",
    ):
        _, parts = texts.setdefault(row["id"], (row["created_at"], []))
        if row["original"] is not None:
            parts.append(row["original"])
    return {(created, " ".join(parts)) for created, parts in texts.values()}


def split_lines(content: str) -> list[str]:
    return [text for line in content.splitlines() if (text := " ".join(line.split()))]


def read_time(value: str | None) -> datetime:
    try:
        moment = datetime.fromisoformat(value or "")
    except ValueError:
        return datetime.now(UTC)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
