from __future__ import annotations

import io

from flask import Blueprint, request, send_file

from ...services.exports import export_note
from ...store import Invalid
from ..validation import (
    LONGEST_TEXT,
    flag,
    json_body,
    language,
    optional_number,
    query_flag,
    query_format,
    query_number,
    services,
    tags,
    text,
)

AUDIO_TYPES = {
    ".aac": "audio/aac",
    ".flac": "audio/flac",
    ".m4a": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".mp4": "video/mp4",
    ".oga": "audio/ogg",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".wav": "audio/wav",
    ".webm": "audio/webm",
}
LONGEST_QUERY = 500

routes = Blueprint("notes", __name__)


@routes.get("/notes")
def list_notes():
    query = request.args.get("q")
    if query and len(query) > LONGEST_QUERY:
        raise Invalid(f"The search text is longer than {LONGEST_QUERY} characters.")
    notes = services().library.list_notes(
        folder_id=query_number("folder"),
        tag=request.args.get("tag") or None,
        query=query,
        deleted=query_flag("deleted"),
    )
    return {"notes": notes}


@routes.get("/notes/<int:note_id>")
def read_note(note_id: int):
    return services().library.note(note_id)


@routes.patch("/notes/<int:note_id>")
def change_note(note_id: int):
    data = json_body("title", "folder_id", "tags", "broke_off")
    changes: dict[str, object] = {}
    if "title" in data:
        changes["title"] = text(data, "title")
    if "folder_id" in data:
        changes["folder_id"] = optional_number(data, "folder_id")
    if "tags" in data:
        changes["tags"] = tags(data)
    if "broke_off" in data:
        if data["broke_off"] is not None:
            raise Invalid("broke_off can only be set to null.")
        changes["broke_off"] = None
    return services().update_note(note_id, changes)


@routes.delete("/notes/<int:note_id>")
def delete_note(note_id: int):
    services().delete_note(note_id)
    return "", 204


@routes.post("/notes/<int:note_id>/restore")
def restore_note(note_id: int):
    return services().restore_note(note_id)


@routes.post("/notes/<int:note_id>/retranscribe")
def retranscribe(note_id: int):
    data = json_body("language", "discard_edits")
    discard_edits = "discard_edits" in data and flag(data, "discard_edits")
    return services().retranscribe(note_id, language(data), discard_edits=discard_edits), 202


@routes.get("/notes/<int:note_id>/audio")
def note_audio(note_id: int):
    path = services().audio_path(note_id)
    response = send_file(
        path, mimetype=AUDIO_TYPES.get(path.suffix, "application/octet-stream"), conditional=True
    )
    response.headers["Accept-Ranges"] = "bytes"
    return response


@routes.get("/notes/<int:note_id>/peaks")
def note_peaks(note_id: int):
    return {"peaks": services().peaks(note_id, query_number("n", 600, least=10, most=5000))}


@routes.get("/notes/<int:note_id>/export")
def download_note(note_id: int):
    data, mimetype, name = export_note(
        services().library, note_id, query_format(), include_hidden=query_flag("all")
    )
    return send_file(io.BytesIO(data), mimetype=mimetype, as_attachment=True, download_name=name)


@routes.post("/notes/<int:note_id>/insights")
def request_insights(note_id: int):
    services().request_insights(note_id)
    return {"note_id": note_id}, 202


@routes.patch("/segments/<int:segment_id>")
def change_segment(segment_id: int):
    data = json_body("text", "speaker_id")
    changes: dict[str, object] = {}
    if "text" in data:
        changes["text"] = text(data, "text", longest=LONGEST_TEXT)
    if "speaker_id" in data:
        changes["speaker_id"] = optional_number(data, "speaker_id")
    segment = services().library.update_segment(segment_id, changes)
    services().note_changed(services().library.segment_note(segment_id))
    return segment


@routes.post("/segments/<int:segment_id>/revert")
def revert_segment(segment_id: int):
    segment = services().library.revert_segment(segment_id)
    services().note_changed(services().library.segment_note(segment_id))
    return segment


@routes.get("/tags")
def list_tags():
    return {"tags": services().library.list_tags()}
