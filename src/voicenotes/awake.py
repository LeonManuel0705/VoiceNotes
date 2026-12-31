from __future__ import annotations

import logging
import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager

log = logging.getLogger(__name__)

CAFFEINATE = "/usr/bin/caffeinate"


@contextmanager
def keep_awake() -> Iterator[None]:
    process = _caffeinate() if sys.platform == "darwin" else None
    try:
        yield
    finally:
        if process is not None:
            process.terminate()
            process.wait()


def _caffeinate() -> subprocess.Popen | None:
    try:
        return subprocess.Popen(
            [CAFFEINATE, "-i", "-w", str(os.getpid())],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        log.warning("This Mac may fall asleep while recording: %s", error)
        return None
