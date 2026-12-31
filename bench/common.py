from __future__ import annotations

import json
import os
import zlib
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path

import numpy as np
from cuda import expose_cuda_libraries

os.environ["ORT_DISABLE_TELEMETRY"] = "1"

SAMPLE_RATE = 16_000
HOME = Path(os.environ.get("VOICENOTES_BENCH_HOME", Path(__file__).parent / "cache"))
DATA = HOME / "data"
MODELS = HOME / "models"
OUTPUT = HOME / "output"
THREADS = int(os.environ.get("VOICENOTES_BENCH_THREADS", "3"))
RESULTS = Path(__file__).parent / "results.json"

expose_cuda_libraries()


@dataclass(frozen=True, slots=True)
class Clip:
    id: str
    dataset: str
    speaker: str
    chapter: str
    text: str
    offset: int
    length: int

    @property
    def seconds(self) -> float:
        return self.length / SAMPLE_RATE


def seed_of(*parts: object) -> int:
    return zlib.crc32("|".join(map(str, parts)).encode())


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    partial.replace(path)


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def remember(path: Path, compute: Callable[[], object]) -> object:
    if not path.exists():
        write_json(path, compute())
    return read_json(path)


def save_dataset(name: str, clips: Sequence[Clip], samples: Sequence[np.ndarray]) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    np.save(DATA / f"{name}.npy", np.concatenate(samples))
    write_json(DATA / f"{name}.json", [asdict(clip) for clip in clips])


@cache
def load_clips(name: str) -> tuple[Clip, ...]:
    return tuple(Clip(**entry) for entry in read_json(DATA / f"{name}.json"))


@cache
def _samples(name: str) -> np.ndarray:
    return np.load(DATA / f"{name}.npy", mmap_mode="r")


def load_audio(clip: Clip) -> np.ndarray:
    block = _samples(clip.dataset)[clip.offset : clip.offset + clip.length]
    return np.asarray(block, dtype=np.float32) / 32768.0


def store_result(section: str, value: object) -> None:
    results = read_json(RESULTS) if RESULTS.exists() else {}
    results[section] = value
    write_json(RESULTS, dict(sorted(results.items())))
