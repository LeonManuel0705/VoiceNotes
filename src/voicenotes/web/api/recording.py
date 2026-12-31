from __future__ import annotations

from flask import Blueprint, jsonify

from ..validation import browser_language, json_body, language, optional_number, optional_text, services

routes = Blueprint("recording", __name__)


@routes.get("/recording")
def current_recording():
    return jsonify(services().recorder.current())


@routes.post("/recording")
def start_recording():
    data = json_body("folder_id", "device", "language")
    recording = services().recorder.start(
        folder_id=optional_number(data, "folder_id"),
        device=optional_text(data, "device"),
        language=language(data),
        browser_language=browser_language(),
    )
    return recording, 201


@routes.post("/recording/pause")
def pause_recording():
    return services().recorder.switch("paused")


@routes.post("/recording/resume")
def resume_recording():
    return services().recorder.switch("recording")


@routes.post("/recording/stop")
def stop_recording():
    return services().recorder.stop(), 202


@routes.delete("/recording")
def discard_recording():
    services().recorder.discard()
    return "", 204
