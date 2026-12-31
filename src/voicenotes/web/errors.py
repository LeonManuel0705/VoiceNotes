from __future__ import annotations

import logging

from flask import Flask, Response, jsonify, request
from werkzeug.exceptions import HTTPException

from ..errors import DiskFull, VoiceNotesError
from ..services.failures import is_disk_full
from ..store import Conflict, Invalid, LibraryError, NotFound

log = logging.getLogger(__name__)

CODES = {
    400: "invalid",
    404: "not_found",
    405: "method_not_allowed",
    413: "too_large",
    415: "unsupported_media_type",
    416: "range_not_satisfiable",
}


class Refused(LibraryError):
    code = "forbidden"


STATUS: dict[type[VoiceNotesError], int] = {
    Invalid: 400,
    Refused: 403,
    NotFound: 404,
    Conflict: 409,
    DiskFull: 507,
}


def answer(status: int, code: str, message: str) -> tuple[Response, int]:
    return jsonify({"error": {"code": code, "message": message}}), status


def handle_errors(app: Flask) -> None:
    @app.errorhandler(VoiceNotesError)
    def known_error(error: VoiceNotesError):
        status = next((STATUS[kind] for kind in type(error).__mro__ if kind in STATUS), 409)
        return answer(status, error.code, str(error))

    @app.errorhandler(HTTPException)
    def http_error(error: HTTPException):
        status = error.code or 500
        response, _ = answer(status, CODES.get(status, "error"), error.description or error.name)
        if error.get_response().headers.get("Allow"):
            response.headers["Allow"] = error.get_response().headers["Allow"]
        return response, status

    @app.errorhandler(Exception)
    def unexpected_error(error: Exception):
        if is_disk_full(error):
            return answer(507, DiskFull.code, "The disk is full.")
        log.error("%s %s failed", request.method, request.path, exc_info=error)
        return answer(
            500, "internal", "Something went wrong inside VoiceNotes. The terminal shows the details."
        )
