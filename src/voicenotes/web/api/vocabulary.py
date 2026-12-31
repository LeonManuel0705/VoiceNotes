from __future__ import annotations

from flask import Blueprint

from ..validation import json_body, services, text

routes = Blueprint("vocabulary", __name__)


@routes.get("/vocabulary")
def list_vocabulary():
    return {"vocabulary": services().library.list_vocabulary()}


@routes.post("/vocabulary")
def add_vocabulary():
    data = json_body("heard", "written")
    return services().library.add_vocabulary(text(data, "heard"), text(data, "written")), 201


@routes.delete("/vocabulary/<int:entry_id>")
def delete_vocabulary(entry_id: int):
    services().library.delete_vocabulary(entry_id)
    return "", 204
