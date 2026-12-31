from __future__ import annotations

import sqlite3

from ..types import KnownVoice
from .database import Database, insert, rows, timestamp, update
from .errors import Conflict, Invalid, NotFound
from .notes import full_note, refresh_note, require_note, require_speaker, touch
from .shapes import blend, pack_embedding, speaker_json, unpack_embedding, voice_json


class Speakers:
    def __init__(self, database: Database) -> None:
        self.database = database

    def note_speakers(self, note_id: int) -> list[dict]:
        with self.database.read() as connection:
            require_note(connection, note_id)
            return speakers_of(connection, note_id)

    def update_speaker(self, note_id: int, speaker_id: int, changes: dict) -> list[dict]:
        with self.database.write() as connection:
            speaker = require_speaker(connection, note_id, speaker_id)
            if "label" in changes:
                label = " ".join((changes["label"] or "").split()) or None
                changes = {**changes, "label": label, "named": int(label is not None)}
                if speaker["voice_id"] and not is_called(connection, speaker["voice_id"], label):
                    changes["voice_id"] = None
            if changes:
                update(connection, "speakers", speaker_id, **changes)
                touch(connection, note_id)
            return speakers_of(connection, note_id)

    def focus_speaker(self, note_id: int, speaker_id: int, on: bool) -> list[dict]:
        with self.database.write() as connection:
            require_speaker(connection, note_id, speaker_id)
            connection.execute(
                "UPDATE speakers SET hidden = (? AND id <> ?) WHERE note_id = ?",
                (int(on), speaker_id, note_id),
            )
            touch(connection, note_id)
            return speakers_of(connection, note_id)

    def merge_speakers(self, note_id: int, speaker_id: int, into: int) -> dict:
        if speaker_id == into:
            raise Invalid("A speaker cannot be merged with itself.")
        with self.database.write() as connection:
            source = require_speaker(connection, note_id, speaker_id)
            target = require_speaker(connection, note_id, into)
            connection.execute(
                "UPDATE segments SET speaker_id = ?, merged = 1 WHERE speaker_id = ?", (into, speaker_id)
            )
            connection.execute(
                "UPDATE segments SET recognised_id = ? WHERE recognised_id = ?", (into, speaker_id)
            )
            connection.execute("DELETE FROM speakers WHERE id = ?", (speaker_id,))
            changes: dict[str, object] = {"hidden": int(source["hidden"] and target["hidden"])}
            if target["label"] is None and source["label"] is not None:
                changes |= {name: source[name] for name in ("label", "named", "voice_id")}
            if source["embedding"] and target["embedding"] and source["encoder"] == target["encoder"]:
                changes["embedding"] = pack_embedding(
                    blend(
                        unpack_embedding(target["embedding"]),
                        target["seconds"],
                        unpack_embedding(source["embedding"]),
                        source["seconds"],
                    )
                )
            update(connection, "speakers", into, **changes)
            touch(connection, note_id)
            refresh_note(connection, note_id)
            return full_note(connection, note_id)

    def remember_speaker(self, note_id: int, speaker_id: int, name: str) -> dict:
        name = clean_name(name)
        with self.database.write() as connection:
            speaker = require_speaker(connection, note_id, speaker_id)
            if not speaker["embedding"]:
                raise Conflict("There is no voice print for this speaker yet.", "no_voice_print")
            embedding = unpack_embedding(speaker["embedding"])
            known = find_voice(connection, name)
            if known is None:
                voice_id = insert(
                    connection,
                    "voices",
                    name=name,
                    color=speaker["color"],
                    encoder=speaker["encoder"],
                    embedding=pack_embedding(embedding),
                    seconds=speaker["seconds"],
                    created_at=timestamp(),
                )
            else:
                voice_id = known["id"]
                seconds = speaker["seconds"]
                if known["encoder"] == speaker["encoder"]:
                    embedding = blend(
                        unpack_embedding(known["embedding"]), known["seconds"], embedding, seconds
                    )
                    seconds += known["seconds"]
                update(
                    connection,
                    "voices",
                    voice_id,
                    encoder=speaker["encoder"],
                    embedding=pack_embedding(embedding),
                    seconds=seconds,
                )
            update(connection, "speakers", speaker_id, label=name, named=1, voice_id=voice_id)
            touch(connection, note_id)
            return voice_json(require_voice(connection, voice_id))

    def voice_print_model(self, note_id: int, speaker_id: int) -> str | None:
        with self.database.read() as connection:
            return require_speaker(connection, note_id, speaker_id)["encoder"]

    def list_voices(self) -> list[dict]:
        with self.database.read() as connection:
            voices = [voice_json(row) for row in rows(connection, "SELECT * FROM voices")]
        return sorted(voices, key=lambda voice: voice["name"].casefold())

    def known_voices(self, encoder: str) -> list[KnownVoice]:
        with self.database.read() as connection:
            return [
                KnownVoice(row["id"], row["name"], unpack_embedding(row["embedding"]), row["color"])
                for row in rows(connection, "SELECT * FROM voices WHERE encoder = ? ORDER BY id", (encoder,))
            ]

    def update_voice(self, voice_id: int, changes: dict) -> dict:
        with self.database.write() as connection:
            voice = require_voice(connection, voice_id)
            if "name" in changes:
                name = clean_name(changes["name"])
                other = find_voice(connection, name)
                if other is not None and other["id"] != voice_id:
                    raise Conflict(f"There is already a voice called {name}.", "name_taken")
                update(connection, "voices", voice_id, name=name)
                connection.execute(
                    "UPDATE speakers SET label = ? WHERE voice_id = ? AND label = ?",
                    (name, voice_id, voice["name"]),
                )
            if "color" in changes:
                update(connection, "voices", voice_id, color=changes["color"])
                recolor(connection, voice_id, changes["color"])
            return voice_json(require_voice(connection, voice_id))

    def delete_voice(self, voice_id: int) -> None:
        with self.database.write() as connection:
            require_voice(connection, voice_id)
            connection.execute("DELETE FROM voices WHERE id = ?", (voice_id,))


def speakers_of(connection: sqlite3.Connection, note_id: int) -> list[dict]:
    return [
        speaker_json(row)
        for row in rows(connection, "SELECT * FROM speakers WHERE note_id = ? ORDER BY position", (note_id,))
    ]


def clean_name(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise Invalid("A voice needs a name.")
    return name


def find_voice(connection: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    wanted = name.casefold()
    return next(
        (row for row in rows(connection, "SELECT * FROM voices") if row["name"].casefold() == wanted), None
    )


def is_called(connection: sqlite3.Connection, voice_id: int, label: str | None) -> bool:
    return label is not None and require_voice(connection, voice_id)["name"].casefold() == label.casefold()


def require_voice(connection: sqlite3.Connection, voice_id: int) -> sqlite3.Row:
    row = connection.execute("SELECT * FROM voices WHERE id = ?", (voice_id,)).fetchone()
    if row is None:
        raise NotFound(f"There is no saved voice {voice_id}.")
    return row


def recolor(connection: sqlite3.Connection, voice_id: int, color: int) -> None:
    for speaker in rows(
        connection, "SELECT id, note_id, color FROM speakers WHERE voice_id = ?", (voice_id,)
    ):
        connection.execute(
            "UPDATE speakers SET color = ? WHERE note_id = ? AND color = ? AND id <> ?",
            (speaker["color"], speaker["note_id"], color, speaker["id"]),
        )
        update(connection, "speakers", speaker["id"], color=color)
