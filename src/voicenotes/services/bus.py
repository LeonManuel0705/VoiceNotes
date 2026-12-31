from __future__ import annotations

import threading
from collections import deque

CAPACITY = 512
LOSSY_CAPACITY = CAPACITY // 2
LOSSY = frozenset(
    {"recording.level", "recording.draft", "note.progress", "insights.progress", "model.progress"}
)

Event = tuple[str, object]


class ListenerClosed(Exception):
    pass


class Listener:
    def __init__(self) -> None:
        self._events: deque[Event] = deque()
        self._changed = threading.Condition()
        self._closed = False

    @property
    def closed(self) -> bool:
        return self._closed

    def offer(self, event: Event) -> bool:
        with self._changed:
            if self._closed:
                return False
            if len(self._events) >= LOSSY_CAPACITY and event[0] in LOSSY:
                return True
            if len(self._events) >= CAPACITY:
                self._closed = True
                self._events.clear()
            else:
                self._events.append(event)
            self._changed.notify()
            return not self._closed

    def next(self, timeout: float) -> Event | None:
        with self._changed:
            self._changed.wait_for(lambda: self._events or self._closed, timeout)
            if self._events:
                return self._events.popleft()
            if self._closed:
                raise ListenerClosed
            return None

    def close(self) -> None:
        with self._changed:
            self._closed = True
            self._changed.notify()


class EventBus:
    def __init__(self) -> None:
        self._listeners: list[Listener] = []
        self._lock = threading.Lock()

    def listen(self) -> Listener:
        listener = Listener()
        with self._lock:
            self._listeners.append(listener)
        return listener

    def leave(self, listener: Listener) -> None:
        listener.close()
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def publish(self, name: str, data: object) -> None:
        with self._lock:
            self._listeners = [listener for listener in self._listeners if listener.offer((name, data))]

    def close(self) -> None:
        with self._lock:
            listeners, self._listeners = self._listeners, []
        for listener in listeners:
            listener.close()

    def __len__(self) -> int:
        with self._lock:
            return len(self._listeners)
