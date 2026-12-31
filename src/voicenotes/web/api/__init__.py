from __future__ import annotations

from flask import Flask

from . import events, folders, imports, notes, recording, settings, speakers, status, vocabulary, voices

BLUEPRINTS = (
    status.routes,
    events.routes,
    recording.routes,
    imports.routes,
    notes.routes,
    speakers.routes,
    voices.routes,
    folders.routes,
    vocabulary.routes,
    settings.routes,
)


def register(app: Flask) -> None:
    for routes in BLUEPRINTS:
        app.register_blueprint(routes, url_prefix="/api")
