from __future__ import annotations

import hashlib
import platform
import shutil
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import Any, Literal

from .errors import ModelDownloadError, ModelMissing, VoiceNotesError

Role = Literal["speech", "voices", "insights"]
Status = Literal["missing", "downloading", "ready", "error"]

SPARE_BYTES = 500_000_000
PROGRESS_STEP = 0.002


@dataclass(frozen=True, slots=True)
class ModelFile:
    name: str
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class ModelSpec:
    id: str
    label: str
    role: Role
    repo: str
    revision: str
    files: tuple[ModelFile, ...]
    required: bool

    @property
    def size(self) -> int:
        return sum(file.size for file in self.files)

    @property
    def size_mb(self) -> int:
        return max(1, round(self.size / 1_000_000))


@dataclass(frozen=True, slots=True)
class ModelState:
    state: Status
    progress: float = 0.0
    error: str | None = None


PARAKEET_MLX = ModelSpec(
    id="parakeet-v3-mlx",
    label="Parakeet v3",
    role="speech",
    repo="mlx-community/parakeet-tdt-0.6b-v3",
    revision="ed2b7e8c15f9aaa0b5772e2efb986255eaef7e15",
    files=(
        ModelFile("config.json", 244_093, "f320f1292511f34ec47f513755fe20fd01dbfc09a925d42730e66059a6e1ef4c"),
        ModelFile(
            "model.safetensors",
            2_508_288_736,
            "05e01c7f396c298cf7d23f61da7b504adeab698f0aaeafd9c82d198625464592",
        ),
    ),
    required=True,
)

PARAKEET_ONNX = ModelSpec(
    id="parakeet-v3-onnx",
    label="Parakeet v3",
    role="speech",
    repo="istupakov/parakeet-tdt-0.6b-v3-onnx",
    revision="14bad591109f9512ad41f964d38c55b3c5d4a67e",
    files=(
        ModelFile("config.json", 221, "eaab520009b972fb278a2ecdadb80661031aac7d14cda8b23b6a89eefe1ddd1c"),
        ModelFile("vocab.txt", 93_939, "d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d"),
        ModelFile(
            "decoder_joint-model.int8.onnx",
            23_543_873,
            "4a4a463225c6fb65618ce2d26b4a38e825a372a170b7dcbc1cd23a3e6d6dc5b0",
        ),
        ModelFile(
            "encoder-model.int8.onnx",
            636_386_400,
            "9aae7296cc0207f48dab8f983a8a359ec21cf7bdc224d0e70af1a817681cc441",
        ),
    ),
    required=True,
)

WHISPER = ModelSpec(
    id="whisper-large-v3-turbo",
    label="Whisper large v3 turbo",
    role="speech",
    repo="deepdml/faster-whisper-large-v3-turbo-ct2",
    revision="4df90f75321148c3a29a9e2351b7ddf8f5b115a8",
    files=(
        ModelFile("config.json", 2_263, "b0253ea6c0d3bea6b1e19e91a02acfd3b53f4467362efcb5a3e6b16c9b3a9b7e"),
        ModelFile(
            "preprocessor_config.json",
            340,
            "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711",
        ),
        ModelFile(
            "tokenizer.json", 2_710_337, "297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd"
        ),
        ModelFile(
            "vocabulary.json", 1_068_114, "c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1"
        ),
        ModelFile(
            "model.bin", 1_617_884_929, "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da"
        ),
    ),
    required=False,
)

VOICE_ENCODER = ModelSpec(
    id="redimnet2-b3",
    label="ReDimNet2 B3",
    role="voices",
    repo="diarizeapp/redimnet2-b3-onnx",
    revision="f14a5ada7fd670519dcb85e199cf721045ae8505",
    files=(
        ModelFile(
            "redimnet2_b3_lm.int8.onnx",
            16_700_773,
            "92db47cd1b618c0e719e63182eaf723fa07ffb7bbc715f7d6c51669ddac7ae0c",
        ),
    ),
    required=True,
)

INSIGHTS = ModelSpec(
    id="insights",
    label="Qwen3 4B",
    role="insights",
    repo="mlx-community/Qwen3-4B-4bit",
    revision="4dcb3d101c2a062e5c1d4bb173588c54ea6c4d25",
    files=(
        ModelFile(
            "added_tokens.json", 707, "c0284b582e14987fbd3d5a2cb2bd139084371ed9acbae488829a1c900833c680"
        ),
        ModelFile("config.json", 937, "b5efdcf3b0035a3638e7228dad4d85f5c4a23f156eb7cdb0b44c8366a5d34d9b"),
        ModelFile(
            "merges.txt", 1_671_853, "8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5"
        ),
        ModelFile(
            "model.safetensors.index.json",
            63_924,
            "f7825defe5865d179c3b593173d37056be5f202dcb7153985cf74e75ecf1628b",
        ),
        ModelFile(
            "special_tokens_map.json", 613, "76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd"
        ),
        ModelFile(
            "tokenizer.json", 11_422_654, "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4"
        ),
        ModelFile(
            "tokenizer_config.json", 9_706, "253153d0738ceb4c668d2eff957714dd2bea0b56de772a9fdccd96cbf517e6a0"
        ),
        ModelFile(
            "vocab.json", 2_776_833, "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910"
        ),
        ModelFile(
            "model.safetensors",
            2_263_022_529,
            "e240c0bdc0ebb0681bf0da0f98d9719fd6ebe269a3633f81542c13e81345651d",
        ),
    ),
    required=False,
)


def is_apple_silicon() -> bool:
    return sys.platform == "darwin" and platform.machine() == "arm64"


def is_installed(module: str) -> bool:
    return find_spec(module) is not None


def catalogue() -> list[ModelSpec]:
    specs = [PARAKEET_MLX if is_apple_silicon() else PARAKEET_ONNX, VOICE_ENCODER]
    if is_apple_silicon() and is_installed("mlx_lm"):
        specs.append(INSIGHTS)
    if is_installed("faster_whisper"):
        specs.append(WHISPER)
    return specs


def _size_of(path: Path) -> int:
    return path.stat().st_size if path.is_file() else 0


def _is_genuine(path: Path, file: ModelFile) -> bool:
    if _size_of(path) != file.size:
        return False
    with path.open("rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest() == file.sha256


class _Tally:
    def __init__(self, total: int, finished: int, report: Callable[[float], None]) -> None:
        self._total = total
        self._finished = finished
        self._received = 0
        self._size = 0
        self._report = report
        self._shown = -1.0
        self._show()

    def begin(self, file: ModelFile) -> None:
        self._received, self._size = 0, file.size

    def add(self, amount: int) -> None:
        self._received = min(self._received + amount, self._size)
        self._show()

    def finish(self) -> None:
        self._finished += self._size
        self._received = 0
        self._show()

    def _show(self) -> None:
        progress = (self._finished + self._received) / self._total
        if progress - self._shown >= PROGRESS_STEP or progress == 1.0 > self._shown:
            self._shown = progress
            self._report(progress)


def _byte_counter(tally: _Tally) -> type:
    from huggingface_hub.utils import tqdm

    class ByteCounter(tqdm):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **{**kwargs, "disable": True})
            tally.add(int(kwargs.get("initial") or 0))

        def update(self, n: float | None = 1) -> None:
            tally.add(int(n or 0))

        def update_transfer(self, n: float | None = 1) -> None:
            return None

        def set_transfer_postfix_str(self, *args: Any, **kwargs: Any) -> None:
            return None

    return ByteCounter


class ModelStore:
    def __init__(self, folder: Path | str) -> None:
        self.folder = Path(folder)
        self._lock = threading.Lock()
        self._active: dict[str, ModelState] = {}

    def is_ready(self, spec: ModelSpec) -> bool:
        return all(_size_of(self._location(spec) / file.name) == file.size for file in spec.files)

    def state(self, spec: ModelSpec) -> ModelState:
        with self._lock:
            active = self._active.get(spec.id)
        if active is not None and active.state == "downloading":
            return active
        if self.is_ready(spec):
            return ModelState("ready", 1.0)
        return active or ModelState("missing")

    def path(self, spec: ModelSpec) -> Path:
        if not self.is_ready(spec):
            raise ModelMissing(f"{spec.label} is not downloaded yet ({spec.size_mb} MB).")
        return self._location(spec)

    def download(self, spec: ModelSpec, on_progress: Callable[[float], None] | None = None) -> Path:
        with self._lock:
            active = self._active.get(spec.id)
            if active is not None and active.state == "downloading":
                raise ModelDownloadError(f"{spec.label} is already being downloaded.")
            self._active[spec.id] = ModelState("downloading")
        try:
            self._fetch(spec, on_progress)
        except VoiceNotesError as error:
            self._set(spec, ModelState("error", error=str(error)))
            raise
        except Exception as error:
            message = self._explain(spec, error)
            self._set(spec, ModelState("error", error=message))
            raise ModelDownloadError(message) from error
        self._set(spec, None)
        return self.path(spec)

    def _location(self, spec: ModelSpec) -> Path:
        return self.folder / spec.id

    def _set(self, spec: ModelSpec, state: ModelState | None) -> None:
        with self._lock:
            if state is None:
                self._active.pop(spec.id, None)
            else:
                self._active[spec.id] = state

    def _fetch(self, spec: ModelSpec, on_progress: Callable[[float], None] | None) -> None:
        from huggingface_hub import constants, hf_hub_download

        constants.HF_HUB_DISABLE_TELEMETRY = True
        target = self._location(spec)
        target.mkdir(parents=True, exist_ok=True)
        pending = [file for file in spec.files if _size_of(target / file.name) != file.size]
        self._require_space(spec, sum(file.size for file in pending))

        def report(progress: float) -> None:
            self._set(spec, ModelState("downloading", progress))
            if on_progress is not None:
                on_progress(progress)

        tally = _Tally(spec.size, spec.size - sum(file.size for file in pending), report)
        for file in pending:
            tally.begin(file)
            hf_hub_download(
                spec.repo,
                file.name,
                revision=spec.revision,
                local_dir=target,
                token=False,
                tqdm_class=_byte_counter(tally),
            )
            if not _is_genuine(target / file.name, file):
                (target / file.name).unlink(missing_ok=True)
                raise ModelDownloadError(f"{file.name} arrived damaged, please try again.")
            tally.finish()

    def _require_space(self, spec: ModelSpec, needed: int) -> None:
        free = shutil.disk_usage(self.folder).free
        if needed and free < needed + SPARE_BYTES:
            raise ModelDownloadError(
                f"{spec.label} needs {needed / 1e9:.1f} GB, only {free / 1e9:.1f} GB are free here."
            )

    def _explain(self, spec: ModelSpec, error: Exception) -> str:
        if isinstance(error, (ConnectionError, TimeoutError)) or type(error).__name__ in {
            "ConnectError",
            "ConnectTimeout",
            "ReadTimeout",
            "LocalEntryNotFoundError",
        }:
            return f"{spec.label} could not be downloaded. Is this computer online?"
        return f"{spec.label} could not be downloaded: {error}"
