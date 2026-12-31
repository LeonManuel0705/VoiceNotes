from __future__ import annotations

import sys
import types
from pathlib import Path

import numpy as np
import pytest

from voicenotes.audio.capture import Microphone, list_devices
from voicenotes.errors import MicrophoneError
from voicenotes.types import SAMPLE_RATE


class PortAudioError(Exception):
    pass


class FakeStream:
    def __init__(self, module, **options) -> None:
        self.module = module
        self.options = options
        self.device = next(d for d in module.known if d["index"] == options["device"])
        self.closed = False

    def start(self) -> None:
        if self.device["name"] not in self.module.plugged:
            raise PortAudioError("Device unavailable")
        self.module.streams.append(self)

    def stop(self) -> None:
        if self.device["name"] not in self.module.plugged:
            raise PortAudioError("Unknown Error")

    def abort(self, ignore_errors) -> None:
        pass

    def close(self, ignore_errors) -> None:
        self.closed = True

    def feed(self, samples: np.ndarray) -> None:
        size = self.options["blocksize"]
        for start in range(0, samples.size, size):
            block = samples[start : start + size, None].copy()
            self.options["callback"](block, len(block), None, None)
            block[:] = 9.0


class FakeSound:
    PortAudioError = PortAudioError
    default = types.SimpleNamespace(hostapi=0)
    rates = types.MappingProxyType({"Built-in": 48_000.0, "Headset": 44_100.0, "Webcam": 32_000.0})

    def __init__(self) -> None:
        self.plugged = ["Built-in", "Headset"]
        self.refreshed = 0
        self.streams: list[FakeStream] = []
        self._initialize()
        self.refreshed = 0

    def _terminate(self) -> None:
        pass

    def _initialize(self) -> None:
        self.refreshed += 1
        inputs = [
            {"name": n, "max_input_channels": 2, "default_samplerate": self.rates[n]} for n in self.plugged
        ]
        speakers = {"name": "Speakers", "max_input_channels": 0, "default_samplerate": 48_000.0}
        twin = {"name": "Headset (other driver)", "max_input_channels": 2, "default_samplerate": 44_100.0}
        self.known = [{**d, "index": i} for i, d in enumerate([speakers, *inputs, twin])]

    def query_devices(self) -> list[dict]:
        return self.known

    def query_hostapis(self, index) -> dict:
        last = len(self.known) - 1
        return {"devices": list(range(last)), "default_input_device": 1 if last > 1 else -1}

    def InputStream(self, **options) -> FakeStream:
        return FakeStream(self, **options)


@pytest.fixture
def sound(monkeypatch):
    module = FakeSound()
    monkeypatch.setitem(sys.modules, "sounddevice", module)
    return module


def opened(microphone: Microphone, sound: FakeSound) -> FakeStream:
    microphone.start(lambda _: None)
    microphone.stop()
    return sound.streams[-1]


def test_only_microphones_of_the_main_driver_are_offered(sound):
    assert list_devices() == [{"name": "Built-in", "default": True}, {"name": "Headset", "default": False}]


@pytest.mark.parametrize(("name", "rate"), [(None, 48_000), ("Headset", 44_100)])
def test_every_microphone_delivers_the_shared_rate_and_the_last_moment(sound, name, rate):
    heard: list[np.ndarray] = []
    microphone = Microphone(name)
    microphone.start(heard.append)
    (stream,) = sound.streams
    time = np.arange(int(2.05 * rate)) / rate
    stream.feed((0.5 * np.sin(2 * np.pi * 440 * time)).astype(np.float32))
    microphone.stop()
    audio = np.concatenate(heard)
    assert audio.dtype == np.float32
    assert audio.size == pytest.approx(2.05 * SAMPLE_RATE, abs=5)
    expected = 0.5 * np.sin(2 * np.pi * 440 * np.arange(audio.size) / SAMPLE_RATE)
    np.testing.assert_allclose(audio[500:-500], expected[500:-500], atol=0.01)
    assert stream.closed


def test_the_device_list_is_not_refreshed_under_a_running_recording(sound):
    microphone = Microphone()
    microphone.start(lambda _: None)
    before = sound.refreshed
    list_devices()
    assert sound.refreshed == before
    microphone.stop()
    list_devices()
    assert sound.refreshed == before + 1


def test_a_microphone_that_left_since_the_program_started_is_not_used(sound):
    sound.plugged = ["Webcam"]
    assert opened(Microphone(), sound).device["name"] == "Webcam"


def test_the_chosen_microphone_is_found_by_name_after_the_order_changed(sound):
    sound.plugged = ["Webcam", "Built-in", "Headset"]
    microphone = Microphone("Headset")
    assert opened(microphone, sound).device["name"] == "Headset"
    assert (microphone.device, microphone.replaced) == ("Headset", False)


def test_the_system_default_steps_in_for_a_missing_microphone(sound):
    sound.plugged = ["Built-in"]
    microphone = Microphone("Headset")
    assert opened(microphone, sound).device["name"] == "Built-in"
    assert (microphone.device, microphone.replaced) == ("Built-in", True)


def test_the_system_default_steps_in_for_a_microphone_that_does_not_open(sound, monkeypatch):
    monkeypatch.setattr(sound, "_initialize", lambda: None)
    sound.plugged = ["Built-in"]
    microphone = Microphone("Headset")
    assert opened(microphone, sound).device["name"] == "Built-in"
    assert microphone.replaced


def test_an_unplugged_microphone_can_be_stopped_and_started_again(sound):
    heard: list[np.ndarray] = []
    microphone = Microphone("Headset")
    microphone.start(heard.append)
    sound.plugged = ["Built-in"]
    microphone.stop()
    microphone.stop()
    assert sound.streams[0].closed
    microphone.start(heard.append)
    sound.streams[1].feed(np.full(48_000, 0.25, dtype=np.float32))
    microphone.stop()
    assert microphone.device == "Built-in"
    assert np.concatenate(heard).size == pytest.approx(SAMPLE_RATE, abs=5)


def test_a_computer_without_a_working_microphone_says_so(sound, monkeypatch):
    sound.plugged = []
    with pytest.raises(MicrophoneError, match="No microphone is connected"):
        Microphone("Headset").start(lambda _: None)
    sound.plugged = ["Built-in"]
    sound._initialize()
    monkeypatch.setattr(sound, "_initialize", lambda: None)
    sound.plugged = []
    with pytest.raises(MicrophoneError, match="Built-in could not be opened: Device unavailable"):
        Microphone().start(lambda _: None)


def test_a_computer_without_a_sound_system_is_explained(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "sounddevice.py").write_text("raise RuntimeError('no server')")
    monkeypatch.syspath_prepend(tmp_path)
    monkeypatch.delitem(sys.modules, "sounddevice", raising=False)
    with pytest.raises(MicrophoneError, match="sound system does not answer"):
        list_devices()
