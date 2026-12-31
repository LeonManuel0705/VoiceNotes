from __future__ import annotations

import re

from .document import single_line

FORBIDDEN = re.compile(r'[\\/|<>:*?"]+')
RESERVED = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", re.IGNORECASE)
LONGEST_NAME = 120


def safe_name(title: str, fallback: str) -> str:
    name = re.sub(r"(?<=\d)[/:](?=\d)", "-", single_line(title))
    name = " ".join(FORBIDDEN.sub(" ", name).split())
    while len(name.encode()) > LONGEST_NAME:
        name = name[:-1]
    name = name.strip(". ")
    if not name:
        return fallback
    return f"{name} {fallback}" if RESERVED.fullmatch(name) else name
