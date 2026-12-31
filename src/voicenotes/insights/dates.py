from __future__ import annotations

import re

WEEKDAY = r"(?:montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonnabend)"
ENGLISH_WEEKDAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday)"
MONTH = r"(?:januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember)"
DAY = rf"(?:(?:\d{{1,2}}\.|\w+ten)\s*{MONTH}\b|\d{{1,2}}\.\s?\d{{1,2}}\.(?!\w))"
DATE = re.compile(
    rf"\b(?:{WEEKDAY}\b(?:,?\s+(?:den\s+)?{DAY})?|{ENGLISH_WEEKDAY}\b|{DAY})",
    re.IGNORECASE,
)


def dates_in(sentence: str) -> set[str]:
    return {match.group().lower() for match in DATE.finditer(sentence)}
