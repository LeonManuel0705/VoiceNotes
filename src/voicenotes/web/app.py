from __future__ import annotations

import mimetypes
from pathlib import Path

from flask import Flask, send_from_directory
from werkzeug.routing import IntegerConverter

from ..services import Services
from .access import ask_for_key
from .api import register
from .errors import handle_errors
from .security import protect
from .validation import LARGEST_ID

STATIC = Path(__file__).parent / "static"
LARGEST_JSON = 2_000_000
LONGEST_ID = 20
FILE_TYPES = {
    ".js": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".webmanifest": "application/manifest+json",
    ".woff2": "font/woff2",
}


class RowId(IntegerConverter):
    def to_python(self, value: str) -> int:
        return min(super().to_python(value[:LONGEST_ID]), LARGEST_ID)


def create_app(services: Services, *, key: str | None) -> Flask:
    for ending, file_type in FILE_TYPES.items():
        mimetypes.add_type(file_type, ending)
    app = Flask("voicenotes", static_folder=STATIC, static_url_path="/static")
    app.config.update(MAX_CONTENT_LENGTH=LARGEST_JSON, SEND_FILE_MAX_AGE_DEFAULT=None)
    app.json.ensure_ascii = False
    app.json.sort_keys = False
    app.json.compact = True
    app.extensions["voicenotes"] = services
    app.url_map.converters["int"] = RowId
    protect(app)
    if key is not None:
        ask_for_key(app, key)
    handle_errors(app)
    register(app)

    @app.get("/")
    def interface():
        return send_from_directory(STATIC, "index.html")

    return app
