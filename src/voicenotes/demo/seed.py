from __future__ import annotations

import json
import sqlite3
import zlib
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from ..audio.files import RecordingWriter
from ..config import Paths
from ..services.waveform import signature_levels
from ..store import Library, LibraryError
from ..store.schema import MIGRATIONS
from .lessons import SEEDED, TEACHER, Lesson
from .script import ENCODER_NAME, analyse_lesson, cast, insights_of
from .sound import murmur

FOLDERS = ("Biologie", "Deutsch", "Geschichte", "Physik")
VOCABULARY = (("Rubisko", "RuBisCO"), ("Calvin Zyklus", "Calvin-Zyklus"), ("Strese Mann", "Stresemann"))
MARKER = "demo"
UNFINISHED = "unfinished"
AUDIO_PREFIX = "demo-"
VERSION = f"{zlib.crc32(repr((MIGRATIONS, SEEDED)).encode()):08x}-4"


def seed(paths: Paths, now: datetime | None = None) -> None:
    paths.ensure()
    found = read_marker(paths.database)
    if found is not None:
        finished = found["version"] != UNFINISHED
        if found["version"] == VERSION or (finished and holds_other_notes(paths.database, found["notes"])):
            return
        remove_library(paths)
    library = Library(paths.database)
    try:
        if library.list_notes() or library.list_notes(deleted=True):
            raise LibraryError(f"{paths.home} holds real notes, so the demo does not use it.", "not_a_demo")
        write_marker(library, UNFINISHED, [])
        folders = {name: library.create_folder(name)["id"] for name in FOLDERS}
        for heard, written in VOCABULARY:
            library.add_vocabulary(heard, written)
        moment = now or datetime.now().astimezone()
        lessons = sorted(SEEDED, key=lambda lesson: -lesson.days_ago)
        write_marker(
            library, VERSION, [add_lesson(library, paths, lesson, folders, moment) for lesson in lessons]
        )
    finally:
        library.close()


def read_marker(database: Path) -> dict | None:
    if not database.is_file():
        return None
    with closing(sqlite3.connect(database)) as connection:
        try:
            row = connection.execute("SELECT value FROM settings WHERE key = ?", (MARKER,)).fetchone()
        except sqlite3.OperationalError:
            return None
    return json.loads(row[0]) if row else None


def write_marker(library: Library, version: str, notes: list[int]) -> None:
    with library.database.write() as connection:
        connection.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            (MARKER, json.dumps({"version": version, "notes": notes})),
        )


def holds_other_notes(database: Path, seeded: list[int]) -> bool:
    with closing(sqlite3.connect(database)) as connection:
        return any(note_id not in seeded for (note_id,) in connection.execute("SELECT id FROM notes"))


def remove_library(paths: Paths) -> None:
    for ending in ("", "-wal", "-shm"):
        paths.database.with_name(paths.database.name + ending).unlink(missing_ok=True)
    for audio in paths.recordings.glob(f"{AUDIO_PREFIX}*.flac"):
        audio.unlink()


def add_lesson(library: Library, paths: Paths, lesson: Lesson, folders: dict[str, int], now: datetime) -> int:
    audio_file = f"{AUDIO_PREFIX}{zlib.crc32(lesson.title.encode()):08x}.flac"
    note_id = library.create_note(
        title=lesson.title,
        source=lesson.source,
        status="processing",
        folder_id=folders[lesson.folder] if lesson.folder else None,
        language=lesson.language,
        audio_file=audio_file if lesson.turns else None,
        created_at=school_day(lesson, now),
        example=True,
    )["id"]
    if not lesson.turns:
        library.fail_note(note_id, "damaged", "The file is damaged or has no audio track.")
        return note_id
    voices = {voice.name: voice.id for voice in library.known_voices(ENCODER_NAME)}
    analysis = analyse_lesson(lesson, voices)
    audio = murmur(analysis.segments, analysis.duration, seed=note_id)
    writer = RecordingWriter(paths.recordings / audio_file)
    writer.write(audio)
    writer.close()
    summary = library.save_analysis(note_id, analysis, encoder=ENCODER_NAME, levels=signature_levels(audio))
    speakers = dict(zip(cast(lesson), summary["speakers"], strict=True))
    if TEACHER in lesson.recognised and TEACHER not in voices:
        library.remember_speaker(note_id, speakers[TEACHER]["id"], TEACHER)
    for name, label in lesson.named.items():
        library.update_speaker(note_id, speakers[name]["id"], {"label": label})
    for name in lesson.hidden:
        library.update_speaker(note_id, speakers[name]["id"], {"hidden": True})
    if lesson.tags:
        library.update_note(note_id, {"tags": list(lesson.tags)})
    if lesson.has_insights and lesson.insights:
        note = library.note(note_id)
        library.save_insights(note, insights_of(lesson, note["segments"]))
    return note_id


def school_day(lesson: Lesson, now: datetime) -> datetime:
    day = last_school_day(now) - timedelta(days=lesson.days_ago)
    day -= timedelta(days=max(0, day.weekday() - 4))
    return day.replace(hour=lesson.clock[0], minute=lesson.clock[1], second=12, microsecond=0)


def last_school_day(now: datetime) -> datetime:
    if now.month == 12 and now.day > 21:
        return now.replace(day=21)
    if now.month == 1 and now.day < 4:
        return now.replace(year=now.year - 1, month=12, day=21)
    return now
