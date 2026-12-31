from __future__ import annotations

import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Job:
    kind: Literal["transcription", "insights"]
    note_id: int


class Worker:
    def __init__(
        self,
        run: Callable[[Job], None],
        *,
        on_idle: Callable[[], None],
        idle_seconds: float,
        on_housekeeping: Callable[[], None],
        housekeeping_seconds: float,
    ) -> None:
        self._run = run
        self._on_idle = on_idle
        self._idle_seconds = idle_seconds
        self._on_housekeeping = on_housekeeping
        self._housekeeping_seconds = housekeeping_seconds
        self._jobs: deque[Job] = deque()
        self._current: Job | None = None
        self._held = False
        self._closing = False
        self._changed = threading.Condition()
        self._thread = threading.Thread(target=self._loop, name="voicenotes-worker", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def submit(self, job: Job, *, first: bool = False) -> None:
        with self._changed:
            if job in self._jobs:
                return
            if first:
                self._jobs.appendleft(job)
            else:
                self._jobs.append(job)
            self._changed.notify_all()

    def open_jobs(self) -> list[Job]:
        with self._changed:
            running = [self._current] if self._current else []
            return list(dict.fromkeys([*running, *self._jobs]))

    def hold(self) -> None:
        with self._changed:
            self._held = True

    def resume(self) -> None:
        with self._changed:
            self._held = False
            self._changed.notify_all()

    def wait_until_done(self, timeout: float) -> bool:
        with self._changed:
            return self._changed.wait_for(lambda: not self._jobs and self._current is None, timeout)

    def close(self, timeout: float) -> None:
        with self._changed:
            self._closing = True
            self._changed.notify_all()
        if self._thread.is_alive():
            self._thread.join(timeout)

    @property
    def current(self) -> Job | None:
        return self._current

    @property
    def closing(self) -> bool:
        return self._closing

    def _loop(self) -> None:
        idle_since: float | None = time.monotonic()
        housekeeping_due = time.monotonic() + self._housekeeping_seconds
        while True:
            now = time.monotonic()
            with self._changed:
                deadline = housekeeping_due
                if idle_since is not None and not self._held:
                    deadline = min(deadline, idle_since + self._idle_seconds)
                self._changed.wait_for(self._has_work, max(0.0, deadline - now))
                if self._closing:
                    return
                job = self._jobs.popleft() if self._jobs and not self._held else None
                self._current = job
            if job is not None:
                self._guarded(lambda job=job: self._run(job))
                with self._changed:
                    self._current = None
                    self._changed.notify_all()
                idle_since = time.monotonic()
                continue
            now = time.monotonic()
            if self._held:
                idle_since = now
            elif idle_since is not None and now >= idle_since + self._idle_seconds:
                self._guarded(self._on_idle)
                idle_since = None
            if now >= housekeeping_due:
                self._guarded(self._on_housekeeping)
                housekeeping_due = now + self._housekeeping_seconds

    def _has_work(self) -> bool:
        return self._closing or (bool(self._jobs) and not self._held)

    def _guarded(self, action: Callable[[], None]) -> None:
        try:
            action()
        except Exception:
            if not self._closing:
                log.exception("Background work failed")
