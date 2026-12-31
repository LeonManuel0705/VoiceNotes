from __future__ import annotations

from flask import Blueprint

from ..validation import json_body, number, services, text

routes = Blueprint("voices", __name__)


@routes.get("/voices")
def list_voices():
    return {"voices": services().library.list_voices()}


@routes.patch("/voices/<int:voice_id>")
def change_voice(voice_id: int):
    data = json_body("name", "color")
    changes: dict[str, object] = {}
    if "name" in data:
        changes["name"] = text(data, "name")
    if "color" in data:
        changes["color"] = number(data, "color", least=0, most=7)
    voice = services().library.update_voice(voice_id, changes)
    services().library_changed()
    return voice


@routes.delete("/voices/<int:voice_id>")
def delete_voice(voice_id: int):
    services().library.delete_voice(voice_id)
    services().library_changed()
    return "", 204
