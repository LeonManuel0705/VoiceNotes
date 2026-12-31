from __future__ import annotations

import sqlite3

from .database import Database, insert, rows, timestamp, update
from .errors import Invalid
from .notes import require_folder

FOLDER_WITH_COUNT = """
SELECT f.id, f.name, f.parent_id, count(n.id) AS notes FROM folders f
LEFT JOIN notes n ON n.folder_id = f.id AND n.deleted_at IS NULL
"""


class Folders:
    def __init__(self, database: Database) -> None:
        self.database = database

    def list_folders(self) -> list[dict]:
        with self.database.read() as connection:
            found = [dict(row) for row in rows(connection, f"{FOLDER_WITH_COUNT} GROUP BY f.id")]
        return sorted(found, key=lambda folder: (folder["name"].casefold(), folder["id"]))

    def folder(self, folder_id: int) -> dict:
        with self.database.read() as connection:
            return folder_json(connection, folder_id)

    def create_folder(self, name: str, parent_id: int | None = None) -> dict:
        with self.database.write() as connection:
            if parent_id is not None:
                require_folder(connection, parent_id)
            folder_id = insert(
                connection, "folders", name=clean_name(name), parent_id=parent_id, created_at=timestamp()
            )
            return folder_json(connection, folder_id)

    def update_folder(self, folder_id: int, changes: dict) -> dict:
        with self.database.write() as connection:
            require_folder(connection, folder_id)
            values: dict[str, object] = {}
            if "name" in changes:
                values["name"] = clean_name(changes["name"])
            if "parent_id" in changes:
                refuse_cycle(connection, folder_id, changes["parent_id"])
                values["parent_id"] = changes["parent_id"]
            if values:
                update(connection, "folders", folder_id, **values)
            return folder_json(connection, folder_id)

    def delete_folder(self, folder_id: int) -> None:
        with self.database.write() as connection:
            parent_id = require_folder(connection, folder_id)["parent_id"]
            connection.execute("UPDATE notes SET folder_id = ? WHERE folder_id = ?", (parent_id, folder_id))
            connection.execute("UPDATE folders SET parent_id = ? WHERE parent_id = ?", (parent_id, folder_id))
            connection.execute("DELETE FROM folders WHERE id = ?", (folder_id,))


def folder_json(connection: sqlite3.Connection, folder_id: int) -> dict:
    require_folder(connection, folder_id)
    return dict(
        connection.execute(f"{FOLDER_WITH_COUNT} WHERE f.id = ? GROUP BY f.id", (folder_id,)).fetchone()
    )


def clean_name(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise Invalid("A folder needs a name.")
    return name


def refuse_cycle(connection: sqlite3.Connection, folder_id: int, parent_id: int | None) -> None:
    while parent_id is not None:
        if parent_id == folder_id:
            raise Invalid("A folder cannot be moved into itself.")
        parent_id = require_folder(connection, parent_id)["parent_id"]
