from __future__ import annotations

import queue
import threading
from collections.abc import Callable
from typing import Any

import av
import numpy as np
from av.audio.resampler import AudioResampler

from ..errors import MicrophoneError
from ..types import SAMPLE_RATE

BLOCK_SECONDS = 0.1

_portaudio = threading.Lock()


def _sounddevice() -> Any:
    try:
        import sounddevice
    except OSError as error:
        raise MicrophoneError("PortAudio is missing, so no microphone can be used.") from error
    except Exception as error:
        raise MicrophoneError("The sound system does not answer, so no microphone can be used.") from error
    return sounddevice


class _Streams:
    def __init__(self) -> None:
        self.open = 0


_streams = _Streams()


def _connected(sounddevice: Any) -> list[dict]:
    try:
        if _streams.open == 0:
            sounddevice._terminate()
            sounddevice._initialize()
        host = sounddevice.query_hostapis(sounddevice.default.hostapi)
        devices = sounddevice.query_devices()
    except sounddevice.PortAudioError as error:
        raise MicrophoneError(f"The microphones could not be listed: {error}") from error
    return [
        device | {"default": device["index"] == host["default_input_device"]}
        for device in devices
        if device["max_input_channels"] > 0 and device["index"] in host["devices"]
    ]


def list_devices() -> list[dict]:
    sounddevice = _sounddevice()
    with _portaudio:
        devices = _connected(sounddevice)
    return [{"name": device["name"], "default": device["default"]} for device in devices]


class Microphone:
    def __init__(self, name: str | None = None) -> None:
        self._name = name
        self._device = name
        self._stream: Any = None
        self._blocks: queue.SimpleQueue[np.ndarray | None] = queue.SimpleQueue()
        self._thread: threading.Thread | None = None

    @property
    def device(self) -> str | None:
        return self._device

    @property
    def replaced(self) -> bool:
        return self._name is not None and self._device != self._name

    def start(self, on_audio: Callable[[np.ndarray], None]) -> None:
        sounddevice = _sounddevice()
        with _portaudio:
            device = self._open(sounddevice)
            _streams.open += 1
        self._device = device["name"]
        self._thread = threading.Thread(
            target=self._convert,
            args=(int(device["default_samplerate"]), on_audio),
            name="voicenotes-microphone",
            daemon=True,
        )
        self._thread.start()

    def _open(self, sounddevice: Any) -> dict:
        connected = _connected(sounddevice)
        chosen = [device for device in connected if device["name"] == self._name][:1]
        usual = [device for device in connected if device["default"] and device not in chosen]
        failure = MicrophoneError("No microphone is connected.")
        for device in chosen + usual:
            try:
                self._stream = self._stream_from(sounddevice, device)
                return device
            except (sounddevice.PortAudioError, ValueError) as error:
                failure = MicrophoneError(f"{device['name']} could not be opened: {error}")
        raise failure

    def _stream_from(self, sounddevice: Any, device: dict) -> Any:
        blocks = self._blocks

        def copy(data: np.ndarray, frames: int, time: Any, status: Any) -> None:
            blocks.put(data[:, 0].copy())

        rate = int(device["default_samplerate"])
        stream = sounddevice.InputStream(
            device=device["index"],
            samplerate=rate,
            channels=1,
            dtype="float32",
            blocksize=round(rate * BLOCK_SECONDS),
            latency="high",
            callback=copy,
        )
        try:
            stream.start()
        except sounddevice.PortAudioError:
            stream.close(ignore_errors=True)
            raise
        return stream

    def stop(self) -> None:
        if self._stream is None:
            return
        sounddevice = _sounddevice()
        stream, self._stream = self._stream, None
        with _portaudio:
            try:
                stream.stop()
            except sounddevice.PortAudioError:
                stream.abort(ignore_errors=True)
            finally:
                stream.close(ignore_errors=True)
                _streams.open -= 1
        self._blocks.put(None)
        self._thread.join()

    def _convert(self, rate: int, on_audio: Callable[[np.ndarray], None]) -> None:
        resampler = AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
        while True:
            block = self._blocks.get()
            if block is None:
                break
            frame = av.AudioFrame.from_ndarray(block[None], format="flt", layout="mono")
            frame.sample_rate = rate
            for converted in resampler.resample(frame):
                on_audio(converted.to_ndarray().reshape(-1))
        for converted in resampler.resample(None):
            on_audio(converted.to_ndarray().reshape(-1))
