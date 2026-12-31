from __future__ import annotations

import stat
from pathlib import Path

import pytest
from conftest import ORIGIN, add_note
from flask.testing import FlaskClient

from voicenotes.services import Services
from voicenotes.web.access import load_key
from voicenotes.web.app import create_app

KEY = "k" * 43
COOKIE = "voicenotes_5252"


@pytest.fixture
def stranger(services: Services) -> FlaskClient:
    return create_app(services, key=KEY).test_client()


def visit(client: FlaskClient, path: str, **options: object):
    return client.get(path, base_url=ORIGIN, **options)


def test_nobody_gets_in_without_the_key(services: Services, stranger: FlaskClient) -> None:
    note_id = add_note(services)
    for path in ("/api/notes", f"/api/notes/{note_id}/audio", "/api/events", "/api/nothing", "/?key=wrong"):
        assert visit(stranger, path).status_code == 403
    response = stranger.post("/api/recording", base_url=ORIGIN, headers={"Origin": ORIGIN}, json={})
    assert (response.status_code, response.json["error"]["code"]) == (403, "key_required")
    assert services.recorder.current() is None
    for wrong in ("", "wrong", KEY[:-1], "ä" * 43):
        stranger.set_cookie(COOKIE, wrong, domain="localhost")
        assert visit(stranger, "/api/notes").status_code == 403


def test_the_page_without_a_key_says_what_to_do(stranger: FlaskClient) -> None:
    german = visit(stranger, "/", headers={"Accept-Language": "de"})
    english = visit(stranger, "/", headers={"Accept-Language": "en"})
    assert (german.status_code, german.mimetype) == (403, "text/html")
    assert "beim Start" in german.text
    assert "when it started" in english.text
    assert KEY not in german.text
    assert visit(stranger, "/static/index.html").status_code == 200


def test_the_link_becomes_a_cookie(stranger: FlaskClient) -> None:
    response = visit(stranger, f"/?key={KEY}")
    assert (response.status_code, response.headers["Location"]) == (303, "/")
    cookie = response.headers["Set-Cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    assert KEY not in cookie
    for attribute in ("HttpOnly", "SameSite=Strict", "Path=/", "Max-Age="):
        assert attribute in cookie
    assert visit(stranger, "/").status_code == 200
    assert visit(stranger, "/api/notes").json == {"notes": []}
    stranger.set_cookie(COOKIE, KEY, domain="localhost")
    assert visit(stranger, "/api/notes").status_code == 403


def test_the_key_stays_the_same_and_private(tmp_path: Path) -> None:
    path = tmp_path / "key"
    key = load_key(path)
    assert len(key) >= 43
    path.chmod(0o644)
    assert load_key(path) == key
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert [file.name for file in tmp_path.iterdir()] == ["key"]


def test_a_cut_off_key_file_never_opens_the_door(tmp_path: Path) -> None:
    path = tmp_path / "key"
    path.write_text("")
    assert len(load_key(path)) >= 43
