from __future__ import annotations

import json
import sqlite3

from .database import rows
from .search import Query, make_snippet

MATCHES_PER_NOTE = 5
TITLE_WEIGHT = 6.0

HAS_FRAGMENT = """n.id IN (
    SELECT rowid FROM title_fragments WHERE title_fragments MATCH ?
    UNION
    SELECT note_id FROM segments WHERE id IN (
        SELECT rowid FROM segment_fragments WHERE segment_fragments MATCH ?
    )
)"""
HAS_SHORT_WORD = "n.id IN (SELECT rowid FROM note_search WHERE note_search MATCH ?)"
RANKED = f"""ranked AS MATERIALIZED (
    SELECT rowid AS id, bm25(note_search, {TITLE_WEIGHT}, 1.0) AS rank
    FROM note_search WHERE note_search MATCH ?
)"""


def note_conditions(query: Query) -> tuple[list[str], list[str]]:
    conditions = [HAS_FRAGMENT] * len(query.long) + [HAS_SHORT_WORD] * len(query.short)
    parameters = [term.fragment for term in query.long for _ in range(2)]
    parameters += [term.start for term in query.short]
    return conditions, parameters


def segment_matches(
    connection: sqlite3.Connection, query: Query, note_ids: list[int]
) -> dict[int, list[dict]]:
    matches = find_segments(connection, query, "AND", note_ids)
    without = [note_id for note_id in note_ids if note_id not in matches]
    if without and len(query.terms) > 1:
        matches |= find_segments(connection, query, "OR", without)
    return matches


def find_segments(
    connection: sqlite3.Connection, query: Query, operator: str, note_ids: list[int]
) -> dict[int, list[dict]]:
    join = f" {operator} ".join
    sources, parameters = [], []
    if query.long:
        sources.append("SELECT rowid AS id FROM segment_fragments WHERE segment_fragments MATCH ?")
        parameters.append(join(term.fragment for term in query.long))
    if query.short:
        sources.append("SELECT rowid AS id FROM segment_search WHERE segment_search MATCH ?")
        parameters.append(join(term.start for term in query.short))
    combined = (" INTERSECT " if operator == "AND" else " UNION ").join(sources)
    found = rows(
        connection,
        f"WITH hits AS MATERIALIZED ({combined}), "
        "starts AS MATERIALIZED (SELECT rowid AS id FROM segment_search WHERE segment_search MATCH ?), "
        "placed AS (SELECT id, row_number() OVER ("
        "PARTITION BY note_id ORDER BY id IN (SELECT id FROM starts) DESC, position) AS place "
        "FROM segments INDEXED BY segments_by_note "
        "WHERE note_id IN (SELECT value FROM json_each(?)) AND id IN (SELECT id FROM hits)) "
        "SELECT s.id, s.note_id, s.start, s.text FROM placed JOIN segments s ON s.id = placed.id "
        "WHERE placed.place <= ? ORDER BY s.note_id, placed.place",
        (*parameters, join(term.start for term in query.terms), json.dumps(note_ids), MATCHES_PER_NOTE),
    )
    matches: dict[int, list[dict]] = {}
    for row in found:
        match = {"segment_id": row["id"], "start": row["start"], "snippet": make_snippet(row["text"], query)}
        matches.setdefault(row["note_id"], []).append(match)
    return matches
