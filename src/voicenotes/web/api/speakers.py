from __future__ import annotations

from flask import Blueprint

from ..validation import flag, json_body, number, optional_text, services, text

routes = Blueprint("speakers", __name__)


@routes.patch("/notes/<int:note_id>/speakers/<int:speaker_id>")
def change_speaker(note_id: int, speaker_id: int):
    data = json_body("label", "hidden", "color")
    changes: dict[str, object] = {}
    if "label" in data:
        changes["label"] = optional_text(data, "label")
    if "hidden" in data:
        changes["hidden"] = flag(data, "hidden")
    if "color" in data:
        changes["color"] = number(data, "color", least=0, most=7)
    speakers = services().library.update_speaker(note_id, speaker_id, changes)
    services().note_changed(note_id)
    return {"speakers": speakers}


@routes.post("/notes/<int:note_id>/speakers/<int:speaker_id>/focus")
def focus_speaker(note_id: int, speaker_id: int):
    speakers = services().library.focus_speaker(note_id, speaker_id, flag(json_body("on"), "on"))
    services().note_changed(note_id)
    return {"speakers": speakers}


@routes.post("/notes/<int:note_id>/speakers/<int:speaker_id>/merge")
def merge_speakers(note_id: int, speaker_id: int):
    note = services().library.merge_speakers(note_id, speaker_id, number(json_body("into"), "into"))
    services().note_changed(note_id)
    return note


@routes.post("/notes/<int:note_id>/speakers/<int:speaker_id>/remember")
def remember_speaker(note_id: int, speaker_id: int):
    return services().remember_speaker(note_id, speaker_id, text(json_body("name"), "name")), 201
