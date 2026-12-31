from __future__ import annotations

import json
import re

from .database import Database, insert, rows, timestamp
from .errors import Invalid, NotFound

DEFAULTS: dict[str, object] = {
    "interface_language": "auto",
    "theme": "auto",
    "speech_language": "auto",
    "keep_audio": True,
    "drop_hesitations": True,
    "device": None,
}

CHOICES = {"interface_language": ("auto", "en", "de"), "theme": ("auto", "light", "dark")}
LANGUAGE = re.compile("auto|[a-z]{2,3}")
LONGEST_DEVICE_NAME = 200


class Preferences:
    def __init__(self, database: Database) -> None:
        self.database = database

    def settings(self) -> dict:
        with self.database.read() as connection:
            stored = {
                row["key"]: json.loads(row["value"]) for row in rows(connection, "SELECT * FROM settings")
            }
        return {key: stored.get(key, default) for key, default in DEFAULTS.items()}

    def update_settings(self, changes: dict) -> dict:
        for key, value in changes.items():
            check_setting(key, value)
        with self.database.write() as connection:
            for key, value in changes.items():
                connection.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                    (key, json.dumps(value)),
                )
        return self.settings()

    def list_vocabulary(self) -> list[dict]:
        with self.database.read() as connection:
            found = [dict(row) for row in rows(connection, "SELECT id, heard, written FROM vocabulary")]
        return sorted(found, key=lambda entry: entry["heard"].casefold())

    def add_vocabulary(self, heard: str, written: str) -> dict:
        heard, written = " ".join(heard.split()), " ".join(written.split())
        if not heard or not written:
            raise Invalid("A vocabulary entry needs what was heard and how it is written.")
        with self.database.write() as connection:
            for row in rows(connection, "SELECT id, heard FROM vocabulary"):
                if row["heard"].casefold() == heard.casefold():
                    connection.execute("DELETE FROM vocabulary WHERE id = ?", (row["id"],))
            entry_id = insert(connection, "vocabulary", heard=heard, written=written, created_at=timestamp())
        return {"id": entry_id, "heard": heard, "written": written}

    def delete_vocabulary(self, entry_id: int) -> None:
        with self.database.write() as connection:
            if not connection.execute("DELETE FROM vocabulary WHERE id = ?", (entry_id,)).rowcount:
                raise NotFound(f"There is no vocabulary entry {entry_id}.")


def check_setting(key: str, value: object) -> None:
    if key not in DEFAULTS:
        raise Invalid(f"There is no setting called {key}.")
    if key in CHOICES:
        valid = value in CHOICES[key]
    elif key == "speech_language":
        valid = isinstance(value, str) and LANGUAGE.fullmatch(value) is not None
    elif key == "device":
        valid = value is None or (isinstance(value, str) and 0 < len(value) <= LONGEST_DEVICE_NAME)
    else:
        valid = isinstance(value, bool)
    if not valid:
        raise Invalid(f"{value!r} is not a valid value for {key}.")
