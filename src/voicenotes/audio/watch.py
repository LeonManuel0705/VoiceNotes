from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Protocol

import numpy as np

from ..types import SAMPLE_RATE

log = logging.getLogger(__name__)

LOST_AFTER = 4.0
SILENT_AFTER = 5.0
FIRST_RETRY = 0.5
LONGEST_RETRY = 15.0

OnAudio = Callable[[np.ndarray], None]


class AudioSource(Protocol):
    @property
    def device(self) -> str | None: ...

    @property
    def replaced(self) -> bool: ...

    def start(self, on_audio: OnAudio) -> None: ...

    def stop(self) -> None: ...


class MicrophoneWatch:
    def __init__(self, source: AudioSource, on_audio: OnAudio, on_notice: Callable[[dict], None]) -> None:
        self._source = source
        self._on_audio = on_audio
        self._on_notice = on_notice
        self._changing = threading.Lock()
        self._ended = False
        self._listening = True
        self._lost = False
        self._zeros = 0
        self._accounted = 0.0
        self._next_try = 0.0
        self._retry = FIRST_RETRY
        self.notice: dict | None = None

    def start(self) -> None:
        self._source.start(self._pass_on)
        self._accounted = time.monotonic()
        self._report(self._usual())

    def stop(self) -> None:
        with self._changing:
            self._ended = True
            self._source.stop()

    def arrived(self, samples: np.ndarray) -> np.ndarray:
        now = time.monotonic()
        if self._lost:
            missing = self._silence_until(now - samples.size / SAMPLE_RATE)
            samples = np.concatenate((missing, samples))
        self._accounted = now
        self._lost = False
        self._retry = FIRST_RETRY
        self._zeros = 0 if samples.any() else self._zeros + samples.size
        self._report("silent" if self._zeros >= SILENT_AFTER * SAMPLE_RATE else self._usual())
        return samples

    def overdue(self) -> np.ndarray:
        now = time.monotonic()
        if not self._lost and now - self._accounted < LOST_AFTER:
            return np.empty(0, dtype=np.float32)
        if not self._lost:
            self._lost = True
            self._next_try = now
            self._report("searching")
        if now >= self._next_try:
            self._reconnect()
        return self._silence_until(time.monotonic())

    def _silence_until(self, moment: float) -> np.ndarray:
        silence = np.zeros(max(int((moment - self._accounted) * SAMPLE_RATE), 0), dtype=np.float32)
        self._accounted += silence.size / SAMPLE_RATE
        return silence

    def _reconnect(self) -> None:
        patience = self._retry
        with self._changing:
            if self._ended:
                return
            try:
                self._listening = False
                self._source.stop()
                self._listening = True
                self._source.start(self._pass_on)
                patience += LOST_AFTER
            except Exception as error:
                log.warning("Still no microphone, next try in %.1f s: %s", patience, error)
        self._next_try = time.monotonic() + patience
        self._retry = min(2 * self._retry, LONGEST_RETRY)

    def _pass_on(self, samples: np.ndarray) -> None:
        if self._listening:
            self._on_audio(samples)

    def _usual(self) -> str:
        return "switched" if self._source.replaced else "clear"

    def _report(self, code: str) -> None:
        notice = {"code": code, "device": self._source.device}
        current = notice if code != "clear" else None
        if current != self.notice:
            self.notice = current
            self._on_notice(notice)
