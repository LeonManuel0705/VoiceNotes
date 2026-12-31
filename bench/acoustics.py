from __future__ import annotations

from collections.abc import Sequence
from functools import cache

import numpy as np
from common import SAMPLE_RATE, load_audio, load_clips
from scipy.signal import fftconvolve, firwin2, welch

BABBLE_VOICES = 6
ROOM_VOLUME = 200.0
SPECTRUM_LIMIT_DB = 15.0


def loudness(audio: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(audio), dtype=np.float64)) + 1e-9)


def at_snr(speech: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    gain = loudness(speech) / loudness(noise) / 10 ** (snr_db / 20)
    return without_clipping(speech + noise * gain)


def without_clipping(audio: np.ndarray) -> np.ndarray:
    peak = float(np.max(np.abs(audio), initial=0.0))
    return (audio / peak * 0.98 if peak > 0.98 else audio).astype(np.float32)


def babble(length: int, rng: np.random.Generator, dataset: str, avoid: Sequence[str] = ()) -> np.ndarray:
    clips = [clip for clip in load_clips(dataset) if clip.speaker not in avoid]
    speakers = rng.choice(sorted({clip.speaker for clip in clips}), BABBLE_VOICES, replace=False)
    mix = np.zeros(length, dtype=np.float32)
    for speaker in speakers:
        own = [clip for clip in clips if clip.speaker == speaker]
        pieces: list[np.ndarray] = []
        while sum(map(len, pieces)) < length:
            audio = load_audio(own[rng.integers(len(own))])
            pieces.append(audio / loudness(audio))
        voice = np.concatenate(pieces)
        start = rng.integers(len(voice) - length + 1)
        mix += voice[start : start + length]
    return mix


def ventilation(length: int, rng: np.random.Generator) -> np.ndarray:
    spectrum = np.fft.rfft(rng.standard_normal(length))
    frequencies = np.maximum(np.fft.rfftfreq(length, 1 / SAMPLE_RATE), 40.0)
    return np.fft.irfft(spectrum / frequencies**0.85, length).astype(np.float32)


def room_response(distance: float, reverberation: float, rng: np.random.Generator) -> np.ndarray:
    length = int(reverberation * SAMPLE_RATE)
    time = np.arange(length) / SAMPLE_RATE
    tail = rng.standard_normal(length) * np.exp(-6.9078 * time / reverberation)
    tail[: int(0.002 * SAMPLE_RATE)] = 0
    critical_distance = 0.057 * np.sqrt(ROOM_VOLUME / reverberation)
    tail *= distance / critical_distance / np.sqrt(np.sum(tail**2))
    tail[0] = 1.0
    return (tail / np.sqrt(np.sum(tail**2))).astype(np.float32)


def in_room(audio: np.ndarray, response: np.ndarray) -> np.ndarray:
    return fftconvolve(audio, response)[: len(audio)].astype(np.float32)


@cache
def _spectrum(dataset: str, speaker: str) -> tuple[np.ndarray, np.ndarray]:
    clips = [clip for clip in load_clips(dataset) if clip.speaker == speaker]
    audio = np.concatenate([load_audio(clip) for clip in clips])
    frequencies, power = welch(audio / loudness(audio), SAMPLE_RATE, nperseg=512)
    decibels = 10 * np.log10(power + 1e-12)
    return frequencies, np.convolve(np.pad(decibels, 4, mode="edge"), np.ones(9) / 9, mode="valid")


@cache
def _common_spectrum(dataset: str) -> np.ndarray:
    speakers = sorted({clip.speaker for clip in load_clips(dataset)})
    return np.mean([_spectrum(dataset, speaker)[1] for speaker in speakers], axis=0)


@cache
def _microphone_filter(dataset: str, speaker: str) -> np.ndarray:
    frequencies, own = _spectrum(dataset, speaker)
    change = np.clip(_common_spectrum(dataset) - own, -SPECTRUM_LIMIT_DB, SPECTRUM_LIMIT_DB)
    return firwin2(257, frequencies, 10 ** (change / 20), fs=SAMPLE_RATE)


def through_common_microphone(audio: np.ndarray, dataset: str, speaker: str) -> np.ndarray:
    return fftconvolve(audio, _microphone_filter(dataset, speaker), mode="same").astype(np.float32)
