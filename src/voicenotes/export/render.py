from __future__ import annotations

import json
from collections.abc import Callable

from .captions import render_srt, render_vtt
from .document import build_document, visible_note
from .filenames import safe_name
from .labels import labels_for
from .pdf import render_pdf
from .plain import render_markdown, render_text
from .word import render_word

WORD_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
LIST_ONLY_FIELDS = {"preview", "signature"}


class ExportError(ValueError):
    pass


def render(note: dict, format: str, *, include_hidden: bool = False) -> tuple[bytes, str, str]:
    if format not in FORMATS:
        raise ExportError(f"Unknown export format {format!r}, expected one of {', '.join(FORMATS)}.")
    mimetype, write = FORMATS[format]
    data = write(visible_note(note, include_hidden=include_hidden))
    name = safe_name(note["title"], labels_for(note["language"]).untitled)
    return data, mimetype, f"{name}.{format}"


def _word(note: dict) -> bytes:
    return render_word(build_document(note), note["created_at"])


def _pdf(note: dict) -> bytes:
    return render_pdf(build_document(note))


def _markdown(note: dict) -> bytes:
    return render_markdown(build_document(note)).encode()


def _text(note: dict) -> bytes:
    return render_text(build_document(note)).encode()


def _srt(note: dict) -> bytes:
    return render_srt(note).encode()


def _vtt(note: dict) -> bytes:
    return render_vtt(note).encode()


def _json(note: dict) -> bytes:
    kept = {name: value for name, value in note.items() if name not in LIST_ONLY_FIELDS}
    return (json.dumps(kept, ensure_ascii=False, indent=2) + "\n").encode()


FORMATS: dict[str, tuple[str, Callable[[dict], bytes]]] = {
    "docx": (WORD_TYPE, _word),
    "pdf": ("application/pdf", _pdf),
    "md": ("text/markdown; charset=utf-8", _markdown),
    "txt": ("text/plain; charset=utf-8", _text),
    "srt": ("application/x-subrip; charset=utf-8", _srt),
    "vtt": ("text/vtt; charset=utf-8", _vtt),
    "json": ("application/json", _json),
}
