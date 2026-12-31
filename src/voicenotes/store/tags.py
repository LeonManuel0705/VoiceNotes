from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterable

from .database import insert


def clean_tag(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lstrip("#")).strip()


def find_tag(connection: sqlite3.Connection, name: str) -> int | None:
    wanted = clean_tag(name).casefold()
    for row in connection.execute("SELECT id, name FROM tags"):
        if row["name"].casefold() == wanted:
            return row["id"]
    return None


def set_tags(connection: sqlite3.Connection, note_id: int, names: Iterable[str]) -> None:
    connection.execute("DELETE FROM note_tags WHERE note_id = ?", (note_id,))
    for name in filter(None, map(clean_tag, names)):
        tag_id = find_tag(connection, name) or insert(connection, "tags", name=name)
        connection.execute(
            "INSERT OR IGNORE INTO note_tags (note_id, tag_id) VALUES (?, ?)", (note_id, tag_id)
        )
    drop_unused_tags(connection)


def drop_unused_tags(connection: sqlite3.Connection) -> None:
    connection.execute("DELETE FROM tags WHERE id NOT IN (SELECT tag_id FROM note_tags)")
