from __future__ import annotations

import threading
import time

import pytest

from voicenotes.services.bus import CAPACITY, LOSSY_CAPACITY, EventBus, ListenerClosed
from voicenotes.services.worker import Job, Worker


def drain(listener) -> list:
    events = []
    while event := listener.next(0):
        events.append(event)
    return events


def test_a_stuck_tab_never_blocks_and_is_dropped() -> None:
    bus = EventBus()
    stuck, healthy = bus.listen(), bus.listen()
    started = time.monotonic()
    for number in range(CAPACITY + 10):
        bus.publish("note.updated", number)
        assert healthy.next(0) == ("note.updated", number)
    assert time.monotonic() - started < 1
    assert len(bus) == 1
    with pytest.raises(ListenerClosed):
        stuck.next(0)


def test_levels_give_way_to_important_events() -> None:
    bus = EventBus()
    listener = bus.listen()
    for _ in range(CAPACITY * 4):
        bus.publish("recording.level", {})
    bus.publish("recording.segment", {"key": 1})
    events = drain(listener)
    assert len(events) == LOSSY_CAPACITY + 1
    assert events[-1][0] == "recording.segment"


def test_waiting_listeners_wake_up_when_the_server_stops() -> None:
    bus = EventBus()
    listener = bus.listen()
    outcome: list[str] = []

    def wait() -> None:
        try:
            listener.next(10)
        except ListenerClosed:
            outcome.append("closed")

    thread = threading.Thread(target=wait)
    thread.start()
    bus.close()
    thread.join(2)
    assert outcome == ["closed"]


def test_the_worker_survives_a_failing_job(caplog: pytest.LogCaptureFixture) -> None:
    done: list[int] = []

    def run(job: Job) -> None:
        if job.note_id == 1:
            raise RuntimeError("broken")
        done.append(job.note_id)

    worker = Worker(
        run, on_idle=lambda: None, idle_seconds=60, on_housekeeping=lambda: None, housekeeping_seconds=60
    )
    worker.hold()
    worker.start()
    for note_id in (1, 2, 2, 3):
        worker.submit(Job("transcription", note_id))
    worker.submit(Job("transcription", 4), first=True)
    assert not worker.wait_until_done(0.05)
    worker.resume()
    assert worker.wait_until_done(2)
    worker.close(1)
    assert done == [4, 2, 3]
    assert "Background work failed" in caplog.text


def test_housekeeping_runs_even_while_jobs_are_held() -> None:
    ran = threading.Event()
    worker = Worker(
        lambda job: None,
        on_idle=lambda: None,
        idle_seconds=60,
        on_housekeeping=ran.set,
        housekeeping_seconds=0.02,
    )
    worker.hold()
    worker.start()
    assert ran.wait(2)
    worker.close(1)
