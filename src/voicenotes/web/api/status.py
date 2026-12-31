from __future__ import annotations

from flask import Blueprint

from ... import __version__
from ..validation import services

routes = Blueprint("status", __name__)


@routes.get("/status")
def status():
    current = services()
    return {
        "version": __version__,
        "demo": current.backend.demo,
        "engine": current.backend.engine(),
        "recording": current.recorder.current(),
        "models": current.backend.models(),
        "jobs": current.jobs(),
    }


@routes.post("/models/<model_id>/download")
def download_model(model_id: str):
    return services().download_model(model_id), 202


@routes.get("/devices")
def devices():
    return {"devices": services().backend.devices()}
