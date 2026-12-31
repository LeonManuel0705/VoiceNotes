from __future__ import annotations

import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import soundfile

from ..errors import AudioError, DiskFull
from ..types import SAMPLE_RATE
from .decode import iter_audio

SYNC_SECONDS = 5.0
RESERVED_BYTES = 100_000_000
LONGEST_PLAUSIBLE_SECONDS = 30 * 24 * 3600


class RecordingWriter:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._require_space()
        self._file = soundfile.SoundFile(
            self.path, "w", samplerate=SAMPLE_RATE, channels=1, format="FLAC", subtype="PCM_16"
        )
        self._samples = 0
        self._synced = 0

    @property
    def seconds(self) -> float:
        return self._samples / SAMPLE_RATE

    def write(self, samples: np.ndarray) -> None:
        with self._explaining():
            self._file.write(samples)
            self._samples += samples.size
            if self._samples - self._synced >= SYNC_SECONDS * SAMPLE_RATE:
                self._file.flush()
                self._synced = self._samples
                self._require_space()

    @contextmanager
    def _explaining(self) -> Iterator[None]:
        try:
            yield
        except soundfile.LibsndfileError as error:
            self._require_space()
            raise AudioError(f"The recording could not be written to the disk: {error}") from error

    def _require_space(self) -> None:
        if shutil.disk_usage(self.path.parent).free < RESERVED_BYTES:
            raise DiskFull("The disk is full. Everything recorded so far is saved.")

    def close(self) -> float:
        if not self._file.closed:
            with self._explaining():
                self._file.close()
        return self.seconds


def _finished_seconds(path: Path) -> float | None:
    try:
        info = soundfile.info(path)
    except soundfile.LibsndfileError:
        return None
    return info.duration if info.duration < LONGEST_PLAUSIBLE_SECONDS else None


def repair(path: Path | str) -> float:
    path = Path(path)
    finished = _finished_seconds(path)
    if finished:
        return finished
    rescued = path.with_name(f"{path.stem}.rescued{path.suffix}")
    writer = RecordingWriter(rescued)
    try:
        for block in iter_audio(path):
            writer.write(block)
    except AudioError:
        writer.close()
        rescued.unlink()
        return 0.0
    seconds = writer.close()
    os.replace(rescued, path)
    return seconds
