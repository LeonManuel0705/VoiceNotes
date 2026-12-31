from __future__ import annotations

import pytest
from conftest import ORIGIN, Browser, FakeBackend, add_note

from voicenotes.services import Services

EVIL = "https://evil.example"
WRITES = [
    ("POST", "/api/recording"),
    ("POST", "/api/recording/stop"),
    ("DELETE", "/api/recording"),
    ("POST", "/api/import"),
    ("DELETE", "/api/notes/1"),
    ("PATCH", "/api/notes/1"),
    ("POST", "/api/models/x/download"),
    ("PATCH", "/api/settings"),
]


@pytest.mark.parametrize(("method", "path"), WRITES)
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Origin": EVIL},
        {"Origin": "null"},
        {"Origin": EVIL, "Sec-Fetch-Site": "cross-site"},
        {"Origin": EVIL, "Sec-Fetch-Site": "same-origin"},
        {"Origin": ORIGIN, "Sec-Fetch-Site": "cross-site"},
        {"Origin": "http://localhost:3000", "Sec-Fetch-Site": "same-site"},
        {"Origin": "https://localhost:5252"},
        {"Origin": "http://localhost:5252.evil.example"},
        {"Origin": "http://127.0.0.1:5252"},
        {"Sec-Fetch-Site": "none"},
        {"Sec-Fetch-Site": "same-site"},
    ],
)
def test_other_websites_cannot_change_anything(
    browser: Browser, method: str, path: str, headers: dict
) -> None:
    response = browser.send(method, path, headers=headers)
    assert response.status_code == 403
    assert response.json["error"]["code"] == "forbidden_origin"


def test_a_form_on_another_website_cannot_start_the_microphone(
    browser: Browser, backend: FakeBackend
) -> None:
    browser.send(
        "POST",
        "/api/recording",
        headers={"Origin": EVIL},
        data="{}",
        content_type="text/plain",
    )
    assert backend.sessions == []


@pytest.mark.parametrize("headers", [{"Origin": ORIGIN}, {"Sec-Fetch-Site": "same-origin"}])
def test_the_own_interface_may_write(browser: Browser, headers: dict) -> None:
    assert browser.send("POST", "/api/folders", headers=headers, json={"name": "Bio"}).status_code == 201


@pytest.mark.parametrize(
    "host",
    [
        "evil.example",
        "evil.example:5252",
        "localhost",
        "localhost:80",
        "localhost:5051",
        "127.0.0.1.evil.example:5252",
        "localhost.:5252",
        "127.0.0.2:5252",
        "0.0.0.0:5252",
        "user@localhost:5252",
        "",
    ],
)
@pytest.mark.parametrize("path", ["/", "/api/notes", "/static/index.html", "/api/events"])
def test_dns_rebinding_is_refused(browser: Browser, host: str, path: str) -> None:
    response = browser.client.get(
        path, base_url=ORIGIN, headers={"Host": host}, environ_overrides={"HTTP_HOST": host}
    )
    assert response.status_code == 403
    assert response.json["error"]["code"] == "forbidden_host"


@pytest.mark.parametrize("host", ["localhost:5252", "127.0.0.1:5252", "[::1]:5252", "LOCALHOST:5252"])
def test_local_names_are_welcome(browser: Browser, host: str) -> None:
    response = browser.client.get("/api/notes", base_url=ORIGIN, environ_overrides={"HTTP_HOST": host})
    assert response.status_code == 200


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_other_websites_cannot_embed_audio_or_exports(
    services: Services, browser: Browser, site: str
) -> None:
    note_id = add_note(services)
    for path in (f"/api/notes/{note_id}/audio", f"/api/notes/{note_id}/export?format=txt", "/api/events"):
        assert browser.get(path, headers={"Sec-Fetch-Site": site}).status_code == 403


def test_a_link_from_another_website_may_open_the_page(browser: Browser) -> None:
    response = browser.get("/", headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"})
    assert response.status_code != 403


@pytest.mark.parametrize("path", ["/", "/api/notes", "/api/nothing", "/static/nothing.js"])
def test_every_answer_carries_the_protective_headers(browser: Browser, path: str) -> None:
    headers = browser.get(path).headers
    policy = headers["Content-Security-Policy"]
    assert "default-src 'none'" in policy
    assert "unsafe" not in policy
    assert "frame-ancestors 'none'" in policy
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Cross-Origin-Resource-Policy"] == "same-origin"
    assert not [name for name, _ in headers if name.startswith("Access-Control")]


def test_preflights_get_no_permission(browser: Browser) -> None:
    response = browser.send(
        "OPTIONS",
        "/api/notes/1",
        headers={"Origin": EVIL, "Access-Control-Request-Method": "DELETE", "Sec-Fetch-Site": "cross-site"},
    )
    assert response.status_code == 403
    assert "Access-Control-Allow-Origin" not in response.headers


@pytest.mark.parametrize(
    "path", ["/static/../app.py", "/static/%2e%2e/app.py", "/static/..%2f..%2fcli/main.py"]
)
def test_static_files_stay_in_their_folder(browser: Browser, path: str) -> None:
    assert browser.get(path).status_code == 404


def test_an_uploaded_page_is_never_served_as_a_page(services: Services, browser: Browser) -> None:
    note = services.library.create_note(title="x", source="file", status="ready", audio_file="x.html")
    (services.paths.recordings / "x.html").write_text("<script>alert(1)</script>")
    response = browser.get(f"/api/notes/{note['id']}/audio")
    assert response.mimetype == "application/octet-stream"


def test_internal_errors_do_not_leak_details(
    services: Services, browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode() -> None:
        raise RuntimeError("/Users/secret/path")

    monkeypatch.setattr(services.library, "list_folders", explode)
    response = browser.get("/api/folders")
    assert response.status_code == 500
    assert response.json["error"]["code"] == "internal"
    assert "secret" not in response.get_data(as_text=True)
