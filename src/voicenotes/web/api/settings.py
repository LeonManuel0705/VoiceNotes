from __future__ import annotations

from flask import Blueprint

from ...store.preferences import DEFAULTS
from ..validation import json_body, services

routes = Blueprint("settings", __name__)


@routes.get("/settings")
def read_settings():
    return services().library.settings()


@routes.patch("/settings")
def change_settings():
    return services().library.update_settings(json_body(*DEFAULTS))
