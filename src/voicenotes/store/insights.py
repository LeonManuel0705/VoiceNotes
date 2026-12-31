from __future__ import annotations

import hashlib
import json
import sqlite3

from .database import insert, timestamp


def fingerprint(note: dict) -> str:
    names = {
        speaker["id"]: speaker["label"] or speaker["position"]
        for speaker in note["speakers"]
        if not speaker["hidden"]
    }
    hidden = set(hidden_segments(note))
    visible = [
        [names.get(segment["speaker_id"]), segment["text"]]
        for segment in note["segments"]
        if segment["id"] not in hidden
    ]
    return hashlib.sha256(json.dumps(visible).encode()).hexdigest()


def hidden_segments(note: dict) -> list[int]:
    hidden = {speaker["id"] for speaker in note["speakers"] if speaker["hidden"]}
    return [segment["id"] for segment in note["segments"] if segment["speaker_id"] in hidden]


def store_insights(connection: sqlite3.Connection, note: dict, insights: dict) -> None:
    connection.execute("DELETE FROM insights WHERE note_id = ?", (note["id"],))
    insert(
        connection,
        "insights",
        note_id=note["id"],
        summary=insights["summary"],
        key_points=json.dumps(insights["key_points"], ensure_ascii=False),
        tasks=json.dumps(insights["tasks"], ensure_ascii=False),
        topics=json.dumps(insights["topics"], ensure_ascii=False),
        model=insights["model"],
        fingerprint=fingerprint(note),
        hidden_segments=json.dumps(hidden_segments(note)),
        created_at=timestamp(),
    )


def read_insights(connection: sqlite3.Connection, note: dict) -> dict | None:
    row = find_row(connection, note["id"])
    if row is None:
        return None
    present = {segment["id"] for segment in note["segments"]}
    return {
        "summary": row["summary"],
        "key_points": json.loads(row["key_points"]),
        "tasks": [
            {**task, "segment_id": task["segment_id"] if task["segment_id"] in present else None}
            for task in json.loads(row["tasks"])
        ],
        "topics": json.loads(row["topics"]),
        "model": row["model"],
        "created_at": row["created_at"],
        "outdated": row["fingerprint"] != fingerprint(note),
    }


def reveal_hidden(connection: sqlite3.Connection, note: dict) -> bool:
    row = find_row(connection, note["id"])
    return row is not None and not set(hidden_segments(note)) <= set(json.loads(row["hidden_segments"]))


def find_row(connection: sqlite3.Connection, note_id: int) -> sqlite3.Row | None:
    return connection.execute("SELECT * FROM insights WHERE note_id = ?", (note_id,)).fetchone()
