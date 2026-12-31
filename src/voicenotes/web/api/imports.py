from __future__ import annotations

import secrets
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import IO

from flask import Blueprint, Request, request

from ...errors import DiskFull
from ...services import Upload
from ...store import Invalid
from ..validation import language, services

LARGEST_UPLOAD = 4 * 1024**3
SPARE_BYTES = 500_000_000

routes = Blueprint("imports", __name__)


class UploadRequest(Request):
    incoming: Path

    def __init__(self, environ: dict, incoming: Path) -> None:
        super().__init__(environ)
        self.incoming = incoming
        self.max_content_length = LARGEST_UPLOAD
        self.stored: list[Path] = []

    def _get_file_stream(self, *_args: object, **_kwargs: object) -> IO[bytes]:
        path = self.incoming / f"{secrets.token_hex(16)}.upload"
        self.stored.append(path)
        return path.open("w+b")


@routes.post("/import")
def import_files():
    current = services()
    current.backend.require_speech()
    if (request.content_length or 0) > shutil.disk_usage(current.incoming).free - SPARE_BYTES:
        raise DiskFull("There is not enough free disk space for this file.")
    received = UploadRequest(request.environ, current.incoming)
    try:
        uploads = take_files(received)
        folder_id, spoken = read_fields(received.form)
        return {"notes": current.import_files(uploads, folder_id=folder_id, language=spoken)}, 202
    finally:
        for path in received.stored:
            path.unlink(missing_ok=True)


def take_files(received: UploadRequest) -> list[Upload]:
    uploads = []
    for file in received.files.getlist("files"):
        file.stream.close()
        path = Path(file.stream.name)
        if file.filename or path.stat().st_size:
            uploads.append(Upload(path, file.filename or "Audio"))
    if not uploads:
        raise Invalid("Choose at least one file.")
    return uploads


def read_fields(form: Mapping[str, str]) -> tuple[int | None, str | None]:
    folder = form.get("folder_id") or None
    if folder is not None and not (folder.isascii() and folder.isdecimal() and len(folder) < 19):
        raise Invalid("folder_id has to be a whole number.")
    return int(folder) if folder else None, language({"language": form.get("language") or None})
