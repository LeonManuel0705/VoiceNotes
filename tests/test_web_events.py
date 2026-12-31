from __future__ import annotations

import http.client
import json
import threading
from collections.abc import Iterator

import pytest
from conftest import FakeBackend, add_note, wait_for

from voicenotes.services import Services
from voicenotes.web.api import events
from voicenotes.web.app import create_app
from voicenotes.web.server import PortTaken, bind, build_server


@pytest.fixture
def port(services: Services) -> Iterator[int]:
    listener = bind("127.0.0.1", 0)
    chosen = listener.getsockname()[1]
    server = build_server(create_app(services, key=None), listener)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    yield chosen
    server.shutdown()
    server.server_close()


def connect(port: int) -> tuple[http.client.HTTPConnection, http.client.HTTPResponse]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request("GET", "/api/events")
    response = connection.getresponse()
    assert response.status == 200
    assert response.getheader("Content-Type").startswith("text/event-stream")
    assert response.readline() == b"retry: 1000\n"
    assert response.readline() == b"\n"
    return connection, response


def read_event(response: http.client.HTTPResponse) -> tuple[str, object]:
    name = response.readline().decode().removeprefix("event: ").strip()
    data = json.loads(response.readline().decode().removeprefix("data: "))
    assert response.readline() == b"\n"
    return name, data


def test_changes_reach_an_open_tab(services: Services, port: int) -> None:
    connection, response = connect(port)
    note_id = add_note(services)
    services.update_note(note_id, {"title": "Zeile 1\nZeile 2 Ümlaut"})
    name, data = read_event(response)
    assert name == "note.updated"
    assert data["title"] == "Zeile 1 Zeile 2 Ümlaut"
    connection.close()


def test_recording_events_arrive_in_order(services: Services, backend: FakeBackend, port: int) -> None:
    connection, response = connect(port)
    services.recorder.start()
    session = backend.sessions[0]
    session.hear(1)
    session.on_event("recording.level", {"level": 0.5, "elapsed": 1.0, "speech": True})
    session.say(1, 0.0, 1.0, "Hallo.")
    seen = [read_event(response)[0] for _ in range(4)]
    assert seen == ["recording.started", "note.updated", "recording.level", "recording.segment"]
    connection.close()


def test_a_closed_tab_is_forgotten(services: Services, port: int, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(events, "KEEP_ALIVE_SECONDS", 0.02)
    connection, response = connect(port)
    assert response.readline() == b": still here\n"
    assert len(services.bus) == 1
    response.close()
    connection.close()
    wait_for(lambda: len(services.bus) == 0)


def test_the_stream_ends_when_the_server_stops(services: Services, port: int) -> None:
    connection, response = connect(port)
    services.bus.close()
    assert response.read() == b""
    connection.close()


def test_a_taken_port_is_reported(port: int) -> None:
    with pytest.raises(PortTaken):
        bind("127.0.0.1", port)


def test_the_real_server_checks_host_and_origin(port: int) -> None:
    def ask(method: str, headers: dict) -> int:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request(method, "/api/folders", body=b'{"name": "x"}', headers=headers)
        status = connection.getresponse().status
        connection.close()
        return status

    json_type = {"Content-Type": "application/json"}
    assert ask("GET", {"Host": "evil.example"}) == 403
    assert ask("GET", {"Host": f"localhost:{port}"}) == 200
    assert ask("POST", json_type) == 403
    assert ask("POST", json_type | {"Origin": "http://evil.example"}) == 403
    assert ask("POST", json_type | {"Origin": f"http://127.0.0.1:{port}"}) == 201
