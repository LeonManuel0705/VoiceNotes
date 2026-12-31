from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

from ..audio.decode import iter_audio
from ..store.signature import SLICES

WINDOW = 80
QUIETEST_SCALE = 0.002


def signature_levels(audio: np.ndarray) -> list[float]:
    return scaled(window_energy(audio), SLICES)


def waveform(path: Path, count: int) -> list[float]:
    return scaled(file_energy(path, path.stat().st_mtime_ns), count)


@lru_cache(maxsize=8)
def file_energy(path: Path, _changed_at: int) -> np.ndarray:
    parts: list[np.ndarray] = []
    rest = np.empty(0, dtype=np.float32)
    for block in iter_audio(path):
        samples = np.concatenate((rest, block))
        whole = samples.size // WINDOW * WINDOW
        parts.append(window_energy(samples[:whole]))
        rest = samples[whole:]
    return np.concatenate(parts)


def window_energy(audio: np.ndarray) -> np.ndarray:
    whole = audio.size // WINDOW * WINDOW
    windows = audio[:whole].reshape(-1, WINDOW)
    return np.einsum("ij,ij->i", windows, windows) / WINDOW


def scaled(energy: np.ndarray, count: int) -> list[float]:
    if not energy.size:
        return [0.0] * count
    edges = np.linspace(0, energy.size, count + 1).astype(np.int64)
    starts = np.minimum(edges[:-1], energy.size - 1)
    lengths = np.maximum(np.diff(edges), 1)
    volumes = np.sqrt(np.add.reduceat(energy.astype(np.float64), starts) / lengths)
    scale = max(float(np.percentile(volumes, 95)), QUIETEST_SCALE)
    return [round(float(volume), 3) for volume in np.minimum(volumes / scale, 1.0)]
