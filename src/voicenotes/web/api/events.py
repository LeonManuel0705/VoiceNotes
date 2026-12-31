from __future__ import annotations

import json
from collections.abc import Iterator

from flask import Blueprint, Response

from ...services.bus import EventBus, Listener, ListenerClosed
from ..validation import services

KEEP_ALIVE_SECONDS = 15.0
RECONNECT_MS = 1000

routes = Blueprint("events", __name__)


@routes.get("/events")
def events():
    bus = services().bus
    return Response(
        stream(bus, bus.listen()),
        mimetype="text/event-stream",
        headers={"X-Accel-Buffering": "no"},
    )


def stream(bus: EventBus, listener: Listener) -> Iterator[str]:
    try:
        yield f"retry: {RECONNECT_MS}\n\n"
        while True:
            event = listener.next(KEEP_ALIVE_SECONDS)
            yield format_event(*event) if event else ": still here\n\n"
    except ListenerClosed:
        return
    finally:
        bus.leave(listener)


def format_event(name: str, data: object) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"
