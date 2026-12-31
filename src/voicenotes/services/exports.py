from __future__ import annotations

import tempfile
import zipfile
from typing import BinaryIO

from ..export import FORMATS, render
from ..store import Conflict, Invalid, Library
from ..store.notes import IN_PROGRESS

TIMED_FORMATS = ("srt", "vtt")
IN_MEMORY_BYTES = 32_000_000


def export_note(
    library: Library, note_id: int, export_format: str, *, include_hidden: bool = False
) -> tuple[bytes, str, str]:
    check_format(export_format)
    note = library.note_for_export(note_id, include_hidden=include_hidden)
    problem = obstacle(note, export_format)
    if problem:
        raise problem
    return render(note, export_format, include_hidden=include_hidden)


def export_folder(library: Library, folder_id: int, export_format: str) -> tuple[BinaryIO, str]:
    check_format(export_format)
    folder = library.folder(folder_id)
    archive: BinaryIO = tempfile.SpooledTemporaryFile(max_size=IN_MEMORY_BYTES)  # noqa: SIM115
    written: set[str] = set()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for folders, note_id in notes_below(library, folder_id):
            note = library.note_for_export(note_id, include_hidden=False)
            if obstacle(note, export_format):
                continue
            data, _, name = render(note, export_format)
            entry = free_name("/".join([*map(safe_name, folders), safe_name(name)]), written)
            bundle.writestr(entry, data)
    if not written:
        archive.close()
        raise Conflict("There is nothing to export in this folder.", "empty_folder")
    archive.seek(0)
    return archive, f"{safe_name(folder['name'])}.zip"


def notes_below(library: Library, folder_id: int) -> list[tuple[list[str], int]]:
    folders = library.list_folders()
    found: list[tuple[list[str], int]] = []
    waiting: list[tuple[int, list[str]]] = [(folder_id, [])]
    while waiting:
        current, names = waiting.pop(0)
        found += [(names, note["id"]) for note in library.list_notes(folder_id=current)]
        waiting += [
            (folder["id"], [*names, folder["name"]]) for folder in folders if folder["parent_id"] == current
        ]
    return found


def obstacle(note: dict, export_format: str) -> Conflict | None:
    if note["status"] in IN_PROGRESS:
        return Conflict("This note is still being transcribed.", "note_busy")
    if not note["segments"]:
        return Conflict("This note has no text to export.", "no_text")
    if note["source"] == "legacy" and export_format in TIMED_FORMATS:
        return Conflict("Notes from the first version have no times, so they have no subtitles.", "no_times")
    return None


def check_format(export_format: str) -> None:
    if export_format not in FORMATS:
        raise Invalid(f"Choose one of these formats: {', '.join(FORMATS)}.")


def safe_name(name: str) -> str:
    cleaned = "".join("-" if sign in '/\\:*?"<>|' or not sign.isprintable() else sign for sign in name)
    return cleaned.strip(" .")[:120] or "Export"


def free_name(entry: str, taken: set[str]) -> str:
    stem, dot, suffix = entry.rpartition(".")
    candidate, number = entry, 2
    while candidate.casefold() in taken:
        candidate = f"{stem} ({number}){dot}{suffix}"
        number += 1
    taken.add(candidate.casefold())
    return candidate
