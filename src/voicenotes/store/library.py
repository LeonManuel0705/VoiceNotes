from __future__ import annotations

from pathlib import Path

from .database import Database
from .folders import Folders
from .notes import Notes
from .preferences import Preferences
from .speakers import Speakers


class Library(Notes, Speakers, Folders, Preferences):
    def __init__(self, path: Path | str) -> None:
        super().__init__(Database(path))

    def close(self) -> None:
        self.database.close()
