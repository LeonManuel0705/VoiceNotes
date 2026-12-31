from __future__ import annotations


def without_sharp_s(column: str) -> str:
    return f"replace(replace({column}, 'ß', 'ss'), 'ẞ', 'SS')"


def follow(source: str, column: str, index: str) -> str:
    old, new = without_sharp_s(f"old.{column}"), without_sharp_s(f"new.{column}")
    enter = f"INSERT INTO {index} (rowid, {column}) VALUES (new.id, {new});"
    leave = f"INSERT INTO {index} ({index}, rowid, {column}) VALUES ('delete', old.id, {old});"
    return f"""
CREATE TRIGGER {index}_enter AFTER INSERT ON {source} BEGIN {enter} END;
CREATE TRIGGER {index}_leave AFTER DELETE ON {source} BEGIN {leave} END;
CREATE TRIGGER {index}_change AFTER UPDATE OF {column} ON {source} BEGIN {leave} {enter} END;
"""


VERSION_1 = f"""
CREATE TABLE folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    parent_id INTEGER REFERENCES folders(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    folder_id INTEGER REFERENCES folders(id) ON DELETE SET NULL,
    status TEXT NOT NULL CHECK (status IN ('recording', 'processing', 'ready', 'failed')),
    source TEXT NOT NULL CHECK (source IN ('microphone', 'file', 'legacy')),
    language TEXT,
    requested_language TEXT,
    engine TEXT,
    duration REAL NOT NULL DEFAULT 0,
    audio_file TEXT,
    error TEXT,
    error_code TEXT,
    broke_off TEXT CHECK (broke_off IN ('disk_full', 'microphone', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0,
    example INTEGER NOT NULL DEFAULT 0,
    levels TEXT NOT NULL DEFAULT '[]',
    signature TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);
CREATE INDEX notes_by_date ON notes (created_at DESC, id DESC);
CREATE INDEX notes_by_folder ON notes (folder_id);

CREATE TABLE voices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    color INTEGER NOT NULL CHECK (color BETWEEN 0 AND 7),
    encoder TEXT NOT NULL,
    embedding BLOB NOT NULL,
    seconds REAL NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE speakers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    position INTEGER NOT NULL CHECK (position >= 1),
    label TEXT,
    named INTEGER NOT NULL DEFAULT 0,
    voice_id INTEGER REFERENCES voices(id) ON DELETE SET NULL,
    color INTEGER NOT NULL CHECK (color BETWEEN 0 AND 7),
    hidden INTEGER NOT NULL DEFAULT 0,
    seconds REAL NOT NULL DEFAULT 0,
    encoder TEXT,
    embedding BLOB
);
CREATE INDEX speakers_by_note ON speakers (note_id, position);
CREATE INDEX speakers_by_voice ON speakers (voice_id);

CREATE TABLE segments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    start REAL NOT NULL,
    end REAL NOT NULL,
    speaker_id INTEGER REFERENCES speakers(id) ON DELETE SET NULL,
    recognised_id INTEGER REFERENCES speakers(id) ON DELETE SET NULL,
    merged INTEGER NOT NULL DEFAULT 0,
    text TEXT NOT NULL,
    original TEXT NOT NULL,
    edited INTEGER NOT NULL DEFAULT 0,
    confidence REAL NOT NULL DEFAULT 1,
    words TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX segments_by_note ON segments (note_id, position);
CREATE INDEX segments_by_speaker ON segments (speaker_id);
CREATE INDEX segments_by_recognised ON segments (recognised_id);

CREATE TABLE tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE note_tags (
    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (note_id, tag_id)
) WITHOUT ROWID;
CREATE INDEX note_tags_by_tag ON note_tags (tag_id);

CREATE TABLE vocabulary (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    heard TEXT NOT NULL,
    written TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE insights (
    note_id INTEGER PRIMARY KEY REFERENCES notes(id) ON DELETE CASCADE,
    summary TEXT NOT NULL,
    key_points TEXT NOT NULL,
    tasks TEXT NOT NULL,
    topics TEXT NOT NULL,
    model TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    hidden_segments TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
) WITHOUT ROWID;

CREATE VIRTUAL TABLE note_search USING fts5 (
    title, body, tokenize = 'unicode61 remove_diacritics 2'
);
CREATE TRIGGER notes_leave_search AFTER DELETE ON notes BEGIN
    DELETE FROM note_search WHERE rowid = old.id;
END;

CREATE VIEW searchable_segments AS SELECT id, {without_sharp_s("text")} AS text FROM segments;
CREATE VIEW searchable_titles AS SELECT id, {without_sharp_s("title")} AS title FROM notes;

CREATE VIRTUAL TABLE segment_search USING fts5 (
    text, content = 'searchable_segments', content_rowid = 'id', tokenize = 'unicode61 remove_diacritics 2'
);
CREATE VIRTUAL TABLE segment_fragments USING fts5 (
    text, content = 'searchable_segments', content_rowid = 'id', tokenize = 'trigram remove_diacritics 1'
);
CREATE VIRTUAL TABLE title_fragments USING fts5 (
    title, content = 'searchable_titles', content_rowid = 'id', tokenize = 'trigram remove_diacritics 1'
);
{follow("segments", "text", "segment_search")}
{follow("segments", "text", "segment_fragments")}
{follow("notes", "title", "title_fragments")}
"""

SEARCH_TABLES = ("note_search", "segment_search", "segment_fragments", "title_fragments")
MIGRATIONS: tuple[str, ...] = (VERSION_1,)
