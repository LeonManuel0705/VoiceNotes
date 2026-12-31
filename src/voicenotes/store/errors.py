from __future__ import annotations

from ..errors import VoiceNotesError


class LibraryError(VoiceNotesError):
    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        if code:
            self.code = code


class Invalid(LibraryError):
    code = "invalid"


class NotFound(LibraryError):
    code = "not_found"


class Conflict(LibraryError):
    code = "conflict"
