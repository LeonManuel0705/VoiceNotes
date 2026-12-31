from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

HOST = "127.0.0.1"
PORT = 5252


def default_home() -> Path:
    override = os.environ.get("VOICENOTES_HOME")
    if override:
        return Path(override).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "VoiceNotes"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "VoiceNotes"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "voicenotes"


@dataclass(frozen=True, slots=True)
class Paths:
    home: Path

    @classmethod
    def resolve(cls, home: Path | str | None = None) -> Paths:
        return cls(Path(home).expanduser() if home else default_home())

    @property
    def database(self) -> Path:
        return self.home / "library.db"

    @property
    def key(self) -> Path:
        return self.home / "key"

    @property
    def lock(self) -> Path:
        return self.home / "running.lock"

    @property
    def port(self) -> Path:
        return self.home / "port"

    @property
    def demo(self) -> Paths:
        return Paths(self.home / "demo")

    @property
    def recordings(self) -> Path:
        return self.home / "recordings"

    @property
    def models(self) -> Path:
        return self.home / "models"

    def ensure(self) -> Paths:
        for folder in (self.home, self.recordings, self.models):
            folder.mkdir(parents=True, exist_ok=True)
        self.home.chmod(0o700)
        return self
