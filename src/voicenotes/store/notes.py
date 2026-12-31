from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Sequence
from datetime import datetime

from ..types import Analysis
from .database import Database, insert, rows, timestamp, update
from .errors import Conflict, Invalid, NotFound
from .insights import read_insights, reveal_hidden, store_insights
from .matches import RANKED, note_conditions, segment_matches
from .search import Query
from .shapes import (
    segment_json,
    speaker_json,
    summary_json,
)
from .signature import draw_signature
from .tags import drop_unused_tags, find_tag, set_tags
from .transcript import (
    bring_back_speakers,
    earlier_speakers,
    match_speakers,
    replace_segments,
    replace_speakers,
)

SUMMARY_COLUMNS = """
n.*, (
    SELECT group_concat(opening.text, ' ') FROM (
        SELECT s.text FROM segments s LEFT JOIN speakers p ON p.id = s.speaker_id
        WHERE s.note_id = n.id AND NOT coalesce(
            p.hidden, EXISTS (SELECT 1 FROM speakers h WHERE h.note_id = n.id AND h.hidden)
        )
        ORDER BY s.position LIMIT 4
    ) AS opening
) AS preview
"""

VISIBLE = "n.deleted_at IS NULL"
IN_PROGRESS = ("recording", "processing")


class Notes:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create_note(
        self,
        *,
        title: str,
        source: str,
        status: str,
        folder_id: int | None = None,
        language: str | None = None,
        audio_file: str | None = None,
        created_at: datetime | None = None,
        example: bool = False,
    ) -> dict:
        created = timestamp(created_at)
        with self.database.write() as connection:
            if folder_id is not None:
                require_folder(connection, folder_id)
            note_id = insert(
                connection,
                "notes",
                title=clean_title(title),
                folder_id=folder_id,
                status=status,
                source=source,
                language=language,
                requested_language=language,
                audio_file=audio_file,
                example=int(example),
                created_at=created,
                updated_at=created,
            )
            index_note(connection, note_id)
            return summary(connection, note_id)

    def note_summary(self, note_id: int) -> dict:
        with self.database.read() as connection:
            return summary(connection, note_id)

    def note(self, note_id: int) -> dict:
        with self.database.read() as connection:
            return full_note(connection, note_id)

    def list_notes(
        self,
        *,
        folder_id: int | None = None,
        tag: str | None = None,
        query: str | None = None,
        deleted: bool = False,
    ) -> list[dict]:
        search = Query.read(query or "")
        if query and query.strip() and not search.terms:
            return []
        conditions: list[str] = ["n.deleted_at IS NOT NULL" if deleted else VISIBLE]
        parameters: list[object] = []
        ranking, join, order = "", "", "n.created_at DESC, n.id DESC"
        if search.terms:
            ranking, join = f"WITH {RANKED}", "LEFT JOIN ranked ON ranked.id = n.id"
            order = f"ranked.rank IS NULL, ranked.rank, {order}"
            wanted, values = note_conditions(search)
            conditions += wanted
            parameters += [" AND ".join(term.start for term in search.terms), *values]
        if folder_id is not None:
            conditions.append("n.folder_id = ?")
            parameters.append(folder_id)
        with self.database.read() as connection:
            if tag is not None:
                conditions.append("n.id IN (SELECT note_id FROM note_tags WHERE tag_id = ?)")
                parameters.append(find_tag(connection, tag))
            found = rows(
                connection,
                f"{ranking} SELECT {SUMMARY_COLUMNS} FROM notes n {join} "
                f"WHERE {' AND '.join(conditions)} ORDER BY {order}",
                parameters,
            )
            notes = summaries(connection, found)
            if search.terms:
                matches = segment_matches(connection, search, [note["id"] for note in notes])
                for note in notes:
                    note["matches"] = matches.get(note["id"], [])
            return notes

    def update_note(self, note_id: int, changes: dict) -> dict:
        with self.database.write() as connection:
            require_note(connection, note_id)
            values: dict[str, object] = {}
            if "title" in changes:
                values["title"] = clean_title(changes["title"])
            if "folder_id" in changes:
                if changes["folder_id"] is not None:
                    require_folder(connection, changes["folder_id"])
                values["folder_id"] = changes["folder_id"]
            if "broke_off" in changes:
                values["broke_off"] = changes["broke_off"]
            update(connection, "notes", note_id, **values, updated_at=timestamp())
            if "tags" in changes:
                set_tags(connection, note_id, changes["tags"])
            if "title" in changes:
                index_note(connection, note_id)
            return summary(connection, note_id)

    def set_status(self, note_id: int, status: str, **columns: object) -> dict:
        with self.database.write() as connection:
            require_note(connection, note_id, deleted=True)
            return change_status(connection, note_id, status, **columns)

    def begin_again(self, note_id: int, *, language: str | None, discard_edits: bool) -> dict:
        with self.database.write() as connection:
            if require_note(connection, note_id)["status"] in IN_PROGRESS:
                raise Conflict("This note is still being transcribed.", "note_busy")
            if not discard_edits and rows(
                connection,
                "SELECT 1 FROM segments WHERE note_id = ? AND "
                "(edited OR merged OR speaker_id IS NOT recognised_id) LIMIT 1",
                (note_id,),
            ):
                raise Conflict("A new transcription would replace what was changed by hand.", "has_edits")
            return change_status(connection, note_id, "processing", requested_language=language)

    def fail_note(self, note_id: int, code: str, message: str) -> dict:
        with self.database.write() as connection:
            require_note(connection, note_id, deleted=True)
            has_text = rows(connection, "SELECT 1 FROM segments WHERE note_id = ? LIMIT 1", (note_id,))
            status = "ready" if has_text else "failed"
            return change_status(connection, note_id, status, error=message, error_code=code)

    def count_attempt(self, note_id: int, step: int = 1) -> None:
        with self.database.write() as connection:
            connection.execute(
                "UPDATE notes SET attempts = max(0, attempts + ?) WHERE id = ?", (step, note_id)
            )

    def set_audio_file(self, note_id: int, audio_file: str | None) -> None:
        with self.database.write() as connection:
            update(connection, "notes", note_id, audio_file=audio_file)

    def set_duration(self, note_id: int, duration: float) -> None:
        with self.database.write() as connection:
            update(connection, "notes", note_id, duration=round(duration, 3))

    def audio_file(self, note_id: int) -> str | None:
        with self.database.read() as connection:
            return require_note(connection, note_id, deleted=True)["audio_file"]

    def requested_language(self, note_id: int) -> str | None:
        with self.database.read() as connection:
            return require_note(connection, note_id, deleted=True)["requested_language"]

    def unfinished_notes(self) -> list[dict]:
        with self.database.read() as connection:
            return [
                dict(row)
                for row in rows(
                    connection,
                    "SELECT id, title, status, audio_file, deleted_at, attempts "
                    "FROM notes WHERE status IN ('recording', 'processing') ORDER BY created_at, id",
                )
            ]

    def delete_note(self, note_id: int) -> None:
        with self.database.write() as connection:
            require_note(connection, note_id)
            update(connection, "notes", note_id, deleted_at=timestamp())

    def restore_note(self, note_id: int) -> dict:
        with self.database.write() as connection:
            require_note(connection, note_id, deleted=True)
            update(connection, "notes", note_id, deleted_at=None)
            return summary(connection, note_id)

    def erase_note(self, note_id: int) -> None:
        with self.database.write() as connection:
            connection.execute("DELETE FROM notes WHERE id = ?", (note_id,))
            drop_unused_tags(connection)

    def deleted_before(self, moment: datetime) -> list[int]:
        with self.database.read() as connection:
            return [
                row["id"]
                for row in rows(connection, "SELECT id FROM notes WHERE deleted_at < ?", (timestamp(moment),))
            ]

    def purge_note(self, note_id: int, moment: datetime, remove_audio: Callable[[str], None]) -> None:
        with self.database.write() as connection:
            for row in rows(
                connection,
                "SELECT audio_file FROM notes WHERE id = ? AND deleted_at < ?",
                (note_id, timestamp(moment)),
            ):
                if row["audio_file"]:
                    remove_audio(row["audio_file"])
                connection.execute("DELETE FROM notes WHERE id = ?", (note_id,))
                drop_unused_tags(connection)

    def save_analysis(
        self, note_id: int, analysis: Analysis, *, encoder: str | None = None, levels: Sequence[float] = ()
    ) -> dict:
        with self.database.write() as connection:
            require_note(connection, note_id, deleted=True)
            earlier = earlier_speakers(connection, note_id)
            matches = match_speakers(analysis, earlier)
            speaker_ids = replace_speakers(connection, note_id, analysis, matches, encoder)
            replace_segments(connection, note_id, analysis.segments, speaker_ids)
            bring_back_speakers(connection, note_id, earlier, matches)
            update(
                connection,
                "notes",
                note_id,
                status="ready",
                error=None,
                error_code=None,
                attempts=0,
                language=analysis.language,
                engine=analysis.engine,
                duration=round(analysis.duration, 3),
                levels=json.dumps(list(levels)),
                updated_at=timestamp(),
            )
            refresh_note(connection, note_id)
            index_note(connection, note_id)
            return summary(connection, note_id)

    def save_live_segments(self, note_id: int, payloads: Sequence[dict]) -> None:
        with self.database.write() as connection:
            require_note(connection, note_id, deleted=True)
            connection.execute("DELETE FROM segments WHERE note_id = ?", (note_id,))
            connection.execute("DELETE FROM speakers WHERE note_id = ?", (note_id,))
            speaker_ids: dict[object, int] = {}
            for payload in payloads:
                speaker = payload["speaker"]
                if speaker and speaker["key"] not in speaker_ids:
                    speaker_ids[speaker["key"]] = insert(
                        connection,
                        "speakers",
                        note_id=note_id,
                        position=speaker["position"],
                        label=speaker["label"],
                        voice_id=existing_voice(connection, speaker["voice_id"]),
                        color=speaker["color"],
                    )
            for position, payload in enumerate(sorted(payloads, key=lambda item: item["start"])):
                speaker = payload["speaker"]
                speaker_id = speaker_ids[speaker["key"]] if speaker else None
                insert(
                    connection,
                    "segments",
                    note_id=note_id,
                    position=position,
                    start=round(payload["start"], 3),
                    end=round(payload["end"], 3),
                    speaker_id=speaker_id,
                    recognised_id=speaker_id,
                    text=payload["text"],
                    original=payload["text"],
                )
            refresh_note(connection, note_id)
            index_note(connection, note_id)

    def save_insights(self, note: dict, insights: dict) -> dict:
        with self.database.write() as connection:
            store_insights(connection, note, insights)
            return full_note(connection, note["id"])["insights"]

    def note_for_export(self, note_id: int, *, include_hidden: bool) -> dict:
        with self.database.read() as connection:
            note = full_note(connection, note_id)
            if not include_hidden and reveal_hidden(connection, note):
                note["insights"] = None
            return note

    def segment_note(self, segment_id: int) -> int:
        with self.database.read() as connection:
            return require_segment(connection, segment_id)["note_id"]

    def update_segment(self, segment_id: int, changes: dict) -> dict:
        with self.database.write() as connection:
            segment = require_segment(connection, segment_id)
            values: dict[str, object] = {}
            if "text" in changes:
                text = " ".join(changes["text"].split())
                if not text:
                    raise Invalid("A segment needs some text.")
                values |= {"text": text, "edited": int(text != segment["original"])}
            if "speaker_id" in changes:
                if changes["speaker_id"] is not None:
                    require_speaker(connection, segment["note_id"], changes["speaker_id"])
                values["speaker_id"] = changes["speaker_id"]
            if values:
                update(connection, "segments", segment_id, **values)
                touch(connection, segment["note_id"])
            if "speaker_id" in changes:
                refresh_note(connection, segment["note_id"])
            if "text" in changes:
                index_note(connection, segment["note_id"])
            return segment_json(require_segment(connection, segment_id))

    def revert_segment(self, segment_id: int) -> dict:
        with self.database.read() as connection:
            original = require_segment(connection, segment_id)["original"]
        return self.update_segment(segment_id, {"text": original})

    def list_tags(self) -> list[dict]:
        with self.database.read() as connection:
            found = rows(
                connection,
                "SELECT t.name, count(*) AS notes FROM tags t JOIN note_tags nt ON nt.tag_id = t.id "
                f"JOIN notes n ON n.id = nt.note_id WHERE {VISIBLE} GROUP BY t.id",
            )
        return sorted((dict(row) for row in found), key=lambda tag: tag["name"].casefold())


def clean_title(title: str) -> str:
    title = " ".join(title.split())
    if not title:
        raise Invalid("A note needs a title.")
    return title


def change_status(connection: sqlite3.Connection, note_id: int, status: str, **columns: object) -> dict:
    changes = {"error": None, "error_code": None, "attempts": 0, **columns}
    update(connection, "notes", note_id, status=status, updated_at=timestamp(), **changes)
    return summary(connection, note_id)


def summary(connection: sqlite3.Connection, note_id: int) -> dict:
    found = rows(connection, f"SELECT {SUMMARY_COLUMNS} FROM notes n WHERE n.id = ?", (note_id,))
    if not found:
        raise NotFound(f"There is no note {note_id}.")
    return summaries(connection, found)[0]


def summaries(connection: sqlite3.Connection, found: list[sqlite3.Row]) -> list[dict]:
    ids = json.dumps([row["id"] for row in found])
    speakers: dict[int, list[dict]] = {row["id"]: [] for row in found}
    tags: dict[int, list[str]] = {row["id"]: [] for row in found}
    for row in rows(
        connection,
        "SELECT * FROM speakers WHERE note_id IN (SELECT value FROM json_each(?)) ORDER BY note_id, position",
        (ids,),
    ):
        speakers[row["note_id"]].append(speaker_json(row))
    for row in rows(
        connection,
        "SELECT nt.note_id, t.name FROM note_tags nt JOIN tags t ON t.id = nt.tag_id "
        "WHERE nt.note_id IN (SELECT value FROM json_each(?))",
        (ids,),
    ):
        tags[row["note_id"]].append(row["name"])
    return [
        summary_json(row, sorted(tags[row["id"]], key=str.casefold), speakers[row["id"]]) for row in found
    ]


def full_note(connection: sqlite3.Connection, note_id: int) -> dict:
    note = summary(connection, note_id)
    require_note(connection, note_id)
    note["segments"] = [
        segment_json(row)
        for row in rows(connection, "SELECT * FROM segments WHERE note_id = ? ORDER BY position", (note_id,))
    ]
    note["insights"] = read_insights(connection, note)
    return note


def require_note(connection: sqlite3.Connection, note_id: int, *, deleted: bool = False) -> sqlite3.Row:
    row = connection.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    if row is None or (row["deleted_at"] is not None and not deleted):
        raise NotFound(f"There is no note {note_id}.")
    return row


def require_folder(connection: sqlite3.Connection, folder_id: int) -> sqlite3.Row:
    row = connection.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()
    if row is None:
        raise NotFound(f"There is no folder {folder_id}.")
    return row


def require_segment(connection: sqlite3.Connection, segment_id: int) -> sqlite3.Row:
    row = connection.execute(
        "SELECT s.*, n.status FROM segments s JOIN notes n ON n.id = s.note_id "
        "WHERE s.id = ? AND n.deleted_at IS NULL",
        (segment_id,),
    ).fetchone()
    if row is None:
        raise NotFound(f"There is no segment {segment_id}.")
    if row["status"] in IN_PROGRESS:
        raise Conflict("This note is still being transcribed.", "note_busy")
    return row


def require_speaker(connection: sqlite3.Connection, note_id: int, speaker_id: int) -> sqlite3.Row:
    require_note(connection, note_id)
    row = connection.execute(
        "SELECT * FROM speakers WHERE id = ? AND note_id = ?", (speaker_id, note_id)
    ).fetchone()
    if row is None:
        raise NotFound(f"Note {note_id} has no speaker {speaker_id}.")
    return row


def touch(connection: sqlite3.Connection, note_id: int) -> None:
    update(connection, "notes", note_id, updated_at=timestamp())


def index_note(connection: sqlite3.Connection, note_id: int) -> None:
    connection.execute("DELETE FROM note_search WHERE rowid = ?", (note_id,))
    connection.execute(
        "INSERT INTO note_search (rowid, title, body) SELECT t.id, t.title, coalesce((SELECT "
        "group_concat(w.text, ' ') FROM segments s JOIN searchable_segments w ON w.id = s.id "
        "WHERE s.note_id = t.id), '') FROM searchable_titles t WHERE t.id = ?",
        (note_id,),
    )


def refresh_note(connection: sqlite3.Connection, note_id: int) -> None:
    connection.execute(
        "UPDATE speakers SET seconds = coalesce((SELECT sum(s.end - s.start) FROM segments s "
        "WHERE s.speaker_id = speakers.id), 0) WHERE note_id = ?",
        (note_id,),
    )
    note = connection.execute("SELECT levels, duration FROM notes WHERE id = ?", (note_id,)).fetchone()
    spans = [
        (row["start"], row["end"], row["speaker_id"])
        for row in rows(
            connection, "SELECT start, end, speaker_id FROM segments WHERE note_id = ?", (note_id,)
        )
    ]
    signature = draw_signature(json.loads(note["levels"]), note["duration"], spans)
    update(connection, "notes", note_id, signature=json.dumps(signature))


def existing_voice(connection: sqlite3.Connection, voice_id: int | None) -> int | None:
    found = connection.execute("SELECT 1 FROM voices WHERE id = ?", (voice_id,)).fetchone()
    return voice_id if found else None
