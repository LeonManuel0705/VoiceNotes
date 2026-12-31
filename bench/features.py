from __future__ import annotations

from functools import cache

import numpy as np

FRAME = 400
HOP = 160
FFT = 512
LOW_HZ = 20.0
HIGH_HZ = 8000.0


def _mel(hertz: np.ndarray | float) -> np.ndarray:
    return 1127.0 * np.log1p(np.asarray(hertz) / 700.0)


@cache
def _mel_filters(bands: int) -> np.ndarray:
    edges = np.linspace(_mel(LOW_HZ), _mel(HIGH_HZ), bands + 2)
    bins = _mel(np.arange(FFT // 2) * 16_000 / FFT)
    left, centre, right = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    rising = (bins - left) / (centre - left)
    falling = (right - bins) / (right - centre)
    return np.maximum(0.0, np.minimum(rising, falling)).astype(np.float32)


@cache
def _window(name: str) -> np.ndarray:
    if name == "hamming":
        return np.hamming(FRAME).astype(np.float32)
    return (np.hanning(FRAME) ** 0.85).astype(np.float32)


def kaldi_fbank(audio: np.ndarray, bands: int = 80, window: str = "hamming") -> np.ndarray:
    frames = np.lib.stride_tricks.sliding_window_view(audio.astype(np.float32), FRAME)[::HOP]
    frames = frames - frames.mean(axis=1, keepdims=True)
    previous = np.concatenate([frames[:, :1], frames[:, :-1]], axis=1)
    frames = (frames - 0.97 * previous) * _window(window)
    power = np.abs(np.fft.rfft(frames, FFT, axis=1)[:, :-1]) ** 2
    return np.log(np.maximum(power.astype(np.float32) @ _mel_filters(bands).T, np.finfo(np.float32).eps))


def normalised_fbank(audio: np.ndarray, window: str, scale: float) -> np.ndarray:
    features = kaldi_fbank(audio * scale, window=window)
    return features - features.mean(axis=0, keepdims=True)
