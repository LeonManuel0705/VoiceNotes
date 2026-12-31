from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TextOptions:
    drop_hesitations: bool = True


DEFAULT_OPTIONS = TextOptions()
