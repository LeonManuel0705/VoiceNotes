from __future__ import annotations

import secrets
from datetime import datetime
from pathlib import Path

from ..config import Paths
from ..store import Library
from .backend import Backend


def listening_options(library: Library, backend: Backend) -> dict:
    encoder = backend.encoder_name
    return {
        "voices": library.known_voices(encoder) if encoder else [],
        "vocabulary": [(entry["heard"], entry["written"]) for entry in library.list_vocabulary()],
        "drop_hesitations": library.settings()["drop_hesitations"],
    }


def spoken_language(language: str) -> str | None:
    return None if language == "auto" else language


def new_audio_path(paths: Paths, suffix: str) -> Path:
    return paths.recordings / f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(4)}{suffix}"
