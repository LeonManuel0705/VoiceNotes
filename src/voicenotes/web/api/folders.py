from __future__ import annotations

from flask import Blueprint, send_file

from ...services.exports import export_folder
from ..validation import json_body, optional_number, query_format, services, text

routes = Blueprint("folders", __name__)


@routes.get("/folders")
def list_folders():
    return {"folders": services().library.list_folders()}


@routes.post("/folders")
def create_folder():
    data = json_body("name", "parent_id")
    folder = services().library.create_folder(text(data, "name"), optional_number(data, "parent_id"))
    services().library_changed()
    return folder, 201


@routes.patch("/folders/<int:folder_id>")
def change_folder(folder_id: int):
    data = json_body("name", "parent_id")
    changes: dict[str, object] = {}
    if "name" in data:
        changes["name"] = text(data, "name")
    if "parent_id" in data:
        changes["parent_id"] = optional_number(data, "parent_id")
    folder = services().library.update_folder(folder_id, changes)
    services().library_changed()
    return folder


@routes.delete("/folders/<int:folder_id>")
def delete_folder(folder_id: int):
    services().library.delete_folder(folder_id)
    services().library_changed()
    return "", 204


@routes.get("/folders/<int:folder_id>/export")
def download_folder(folder_id: int):
    archive, name = export_folder(services().library, folder_id, query_format())
    return send_file(archive, mimetype="application/zip", as_attachment=True, download_name=name)
