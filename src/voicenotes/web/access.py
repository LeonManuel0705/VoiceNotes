from __future__ import annotations

import hmac
import os
import secrets
from pathlib import Path

from flask import Flask, Request, Response, redirect, request

from .errors import Refused
from .validation import browser_language

COOKIE_SECONDS = 400 * 24 * 3600
KEY_LENGTH = 43
CLOSED_PAGE = """<!doctype html>
<html lang="{language}">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>VoiceNotes</title>
<h1>VoiceNotes</h1>
<p>{text}</p>
<p><a href="/">{again}</a></p>
</html>
"""
CLOSED_TEXTS = {
    "de": {
        "text": "Öffne den Link, den VoiceNotes beim Start im Terminal ausgegeben hat. "
        "Danach merkt sich dieser Browser den Zugang.",
        "again": "Noch einmal versuchen",
    },
    "en": {
        "text": "Open the link that VoiceNotes printed in the terminal when it started. "
        "After that, this browser remembers it.",
        "again": "Try again",
    },
}


def load_key(path: Path) -> str:
    if not path.is_file() or path.stat().st_size < KEY_LENGTH:
        draft = path.with_name("key.new")
        draft.unlink(missing_ok=True)
        with os.fdopen(os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
            file.write(secrets.token_urlsafe(32))
        draft.replace(path)
    path.chmod(0o600)
    return path.read_text()


def ask_for_key(app: Flask, key: str) -> None:
    ticket = hmac.new(key.encode(), b"voicenotes cookie", "sha256").hexdigest()

    @app.before_request
    def refuse_without_key() -> Response | tuple[str, int] | None:
        if request.endpoint == "static":
            return None
        if request.path == "/" and matches(request.args.get("key"), key):
            return remember(redirect("/", 303), ticket)
        if matches(request.cookies.get(cookie_name(request)), ticket):
            return None
        if request.path.startswith("/api/"):
            raise Refused("Open the link that VoiceNotes printed when it started.", "key_required")
        language = browser_language()
        return CLOSED_PAGE.format(language=language, **CLOSED_TEXTS[language]), 403

    @app.after_request
    def stay_open(response: Response) -> Response:
        if request.path == "/" and response.status_code == 200:
            remember(response, ticket)
        return response


def matches(given: str | None, expected: str) -> bool:
    return given is not None and secrets.compare_digest(given.encode(), expected.encode())


def remember(response: Response, ticket: str) -> Response:
    response.set_cookie(
        cookie_name(request), ticket, max_age=COOKIE_SECONDS, httponly=True, samesite="Strict"
    )
    return response


def cookie_name(incoming: Request) -> str:
    return f"voicenotes_{incoming.environ['SERVER_PORT']}"
