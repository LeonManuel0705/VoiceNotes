from __future__ import annotations

import os
import sys
from typing import TextIO

BAR_WIDTH = 24


class CommandError(Exception):
    pass


def command_name() -> str:
    return os.environ.get("VOICENOTES_COMMAND", "voicenotes")


class ProgressLine:
    def __init__(self, label: str, stream: TextIO | None = None) -> None:
        self._label = label
        self._stream = stream or sys.stderr
        self._visible = self._stream.isatty()
        self._shown = ""

    def update(self, step: str, progress: float) -> None:
        if not self._visible:
            return
        filled = round(min(max(progress, 0.0), 1.0) * BAR_WIDTH)
        bar = "#" * filled + "." * (BAR_WIDTH - filled)
        line = f"{self._label}  [{bar}] {progress:4.0%}  {step}"
        if line != self._shown:
            self._stream.write(f"\r{line.ljust(len(self._shown))}")
            self._stream.flush()
            self._shown = line

    def clear(self) -> None:
        if self._shown:
            self._stream.write("\r" + " " * len(self._shown) + "\r")
            self._stream.flush()
            self._shown = ""


def note(text: str) -> None:
    print(text, file=sys.stderr)


def interface_language() -> str:
    import locale

    code = locale.getlocale()[0] or ""
    return "de" if code.lower().startswith(("de", "german")) else "en"
