from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import av
import numpy as np
from av.audio.resampler import AudioResampler

from ..errors import AudioError, DamagedAudio, NoAudio, TooLong
from ..types import SAMPLE_RATE

CONTAINERS = "aac,aiff,amr,asf,avi,caf,flac,matroska,mov,mp3,mpeg,mpegts,ogg,w64,wav,webm"
LONGEST_SECONDS = 12 * 3600
FIRST_GUESS_SECONDS = 60.0
HEADROOM_SECONDS = 1.0
TOLERATED_GAP = 0.1
LONGEST_GAP = 3600.0


def _open(path: Path) -> av.container.InputContainer:
    if not path.is_file():
        raise AudioError(f"{path.name} does not exist.")
    if path.stat().st_size == 0:
        raise DamagedAudio(f"{path.name} is empty.")
    try:
        container = av.open(str(path), container_options={"format_whitelist": CONTAINERS})
    except (av.FFmpegError, ValueError) as error:
        raise DamagedAudio(f"{path.name} is damaged or not an audio file.") from error
    if not container.streams.audio:
        container.close()
        raise NoAudio(f"{path.name} contains no sound.")
    return container


def _frames(container: av.container.InputContainer) -> Iterator[av.AudioFrame]:
    packets = container.demux(container.streams.audio[0])
    while True:
        try:
            packet = next(packets)
        except (StopIteration, av.FFmpegError):
            return
        try:
            yield from packet.decode()
        except av.FFmpegError:
            continue


def _declared_duration(container: av.container.InputContainer) -> float | None:
    stream = container.streams.audio[0]
    if stream.duration and stream.time_base:
        return float(stream.duration * stream.time_base)
    if container.duration:
        return container.duration / av.time_base
    return None


class _Timeline:
    def __init__(self, container: av.container.InputContainer) -> None:
        self._begin = (container.start_time or 0) / av.time_base
        self._setup: tuple | None = None
        self._resampler: AudioResampler | None = None
        self._samples = 0

    def add(self, frame: av.AudioFrame) -> Iterator[np.ndarray]:
        missing = self._missing_before(frame)
        setup = frame.format.name, frame.layout.name, frame.sample_rate
        if missing or setup != self._setup:
            yield from self.finish()
            self._setup = setup
            self._resampler = AudioResampler(
                format="flt", layout="mono", rate=SAMPLE_RATE, options={"rematrix_maxval": "1.0"}
            )
        if missing:
            self._samples += missing
            yield np.zeros(missing, dtype=np.float32)
        yield from self._convert(frame)

    def finish(self) -> Iterator[np.ndarray]:
        if self._resampler is not None:
            yield from self._convert(None)

    def _convert(self, frame: av.AudioFrame | None) -> Iterator[np.ndarray]:
        for converted in self._resampler.resample(frame):
            self._samples += converted.samples
            yield converted.to_ndarray().reshape(-1)

    def _missing_before(self, frame: av.AudioFrame) -> int:
        if frame.time is None:
            return 0
        gap = frame.time - self._begin - self._samples / SAMPLE_RATE
        return round(gap * SAMPLE_RATE) if TOLERATED_GAP < gap <= LONGEST_GAP else 0


def iter_audio(path: Path | str) -> Iterator[np.ndarray]:
    path = Path(path)
    found = False
    with _open(path) as container:
        timeline = _Timeline(container)
        for frame in _frames(container):
            for block in timeline.add(frame):
                found = True
                yield block
        yield from timeline.finish()
    if not found:
        raise NoAudio(f"{path.name} contains no readable sound.")


def load_audio(path: Path | str) -> np.ndarray:
    path = Path(path)
    with _open(path) as container:
        expected = _declared_duration(container) or FIRST_GUESS_SECONDS
    most = LONGEST_SECONDS * SAMPLE_RATE
    samples = np.empty(min(int((expected + HEADROOM_SECONDS) * SAMPLE_RATE), most), dtype=np.float32)
    filled = 0
    for block in iter_audio(path):
        end = filled + block.size
        if end > most:
            raise TooLong(f"{path.name} is longer than {LONGEST_SECONDS // 3600} hours.")
        if end > samples.size:
            samples = np.concatenate((samples[:filled], np.empty(max(filled, block.size), dtype=np.float32)))
        samples[filled:end] = block
        filled = end
    return samples[:filled]


def audio_duration(path: Path | str) -> float:
    path = Path(path)
    with _open(path) as container:
        declared = _declared_duration(container)
    if declared is not None:
        return declared
    return sum(block.size for block in iter_audio(path)) / SAMPLE_RATE
