from __future__ import annotations

import os
import platform
import shutil
import sqlite3
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from .. import __version__
from ..config import Paths
from ..errors import MicrophoneError
from ..models import ModelSpec, ModelStore, catalogue, is_apple_silicon, is_installed
from ..store.database import LEAST_SQLITE
from .terminal import command_name

LEAST_PYTHON = (3, 12)
COMFORTABLE_BYTES = 5_000_000_000
MICROPHONE_HELP = "Connect one and allow access in the system settings. Importing files works without."


@dataclass(frozen=True, slots=True)
class Check:
    name: str
    state: Literal["ok", "hint", "problem"]
    detail: str


def doctor() -> int:
    paths = Paths.resolve()
    checks = [
        Check("System", "ok", f"{platform.system()} {platform.release()} on {platform.machine()}"),
        check_python(),
        check_sqlite(sqlite3.sqlite_version_info),
        check_microphone(list_microphones),
        *check_models(ModelStore(paths.models)),
        *check_summaries(is_apple_silicon(), is_installed("mlx_lm")),
        check_space(paths),
        check_library(paths),
    ]
    print(f"VoiceNotes {__version__}")
    for check in checks:
        print(f"{check.state:<8} {check.name:<22} {check.detail}")
    return 1 if any(check.state == "problem" for check in checks) else 0


def check_python() -> Check:
    version = platform.python_version()
    if sys.version_info[:2] >= LEAST_PYTHON:
        return Check("Python", "ok", version)
    return Check("Python", "problem", f"{version} is too old. Install Python 3.12 or newer from python.org.")


def check_sqlite(version: tuple[int, ...]) -> Check:
    shown = ".".join(map(str, version))
    if version >= LEAST_SQLITE:
        return Check("SQLite", "ok", shown)
    return Check("SQLite", "problem", f"{shown} is too old. Install a current Python from python.org.")


def list_microphones() -> list[dict]:
    from ..audio.capture import list_devices

    return list_devices()


def check_microphone(find: Callable[[], list[dict]]) -> Check:
    try:
        devices = find()
    except (MicrophoneError, OSError) as error:
        return Check("Microphone", "hint", f"{error} {MICROPHONE_HELP}")
    if not devices:
        return Check("Microphone", "hint", f"None found. {MICROPHONE_HELP}")
    chosen = next((device for device in devices if device["default"]), devices[0])
    return Check("Microphone", "ok", f"{chosen['name']} ({len(devices)} found)")


def check_models(store: ModelStore) -> list[Check]:
    return [check_model(store, spec) for spec in catalogue()]


def check_model(store: ModelStore, spec: ModelSpec) -> Check:
    if store.is_ready(spec):
        return Check(spec.label, "ok", "downloaded")
    command = f"{command_name()} models download {spec.id}"
    if spec.required:
        return Check(spec.label, "problem", f"Missing, {spec.size_mb} MB. Run: {command}")
    return Check(spec.label, "hint", f"Optional, {spec.size_mb} MB. Run: {command}")


def check_summaries(possible: bool, installed: bool) -> list[Check]:
    if possible and not installed:
        return [Check("Summaries", "hint", 'Optional. Run: pip install "voicenotes[insights]"')]
    return []


def check_space(paths: Paths) -> Check:
    folder = next(folder for folder in (paths.home, *paths.home.parents) if folder.exists())
    free = shutil.disk_usage(folder).free
    shown = f"{free / 1e9:.0f} GB free"
    if free >= COMFORTABLE_BYTES:
        return Check("Disk space", "ok", shown)
    return Check("Disk space", "hint", f"{shown}. Free some space, models and long lectures need about 5 GB.")


def check_library(paths: Paths) -> Check:
    if not paths.home.exists():
        return Check("Library", "ok", f"{paths.home}, created at the first start")
    if os.access(paths.home, os.W_OK):
        return Check("Library", "ok", str(paths.home))
    return Check("Library", "problem", f"{paths.home} is not writable. Allow writing or set VOICENOTES_HOME.")
