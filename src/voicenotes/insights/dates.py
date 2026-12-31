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

LATER_DAY = (
    rf"{WEEKDAY}|sonntag|{MONTH}|(?:über)?morgen|{ENGLISH_WEEKDAY}|sunday|tomorrow|\d{{1,2}}(?:st|nd|rd|th)"
    r"|january|february|june|july|october|december|\d{1,2}\.\s?\d{1,2}\.(?!\w)"
)
LATER_LESSON = (
    r"(?:nächste|kommende)[nrsm]? (?:stunde|woche|mal)|wochenende|ferien|zu ?hause|daheim|hausaufgaben?"
    r"|next (?:lesson|week|time)|weekend|at home|homework|deadline|due"
)
ANNOUNCED = re.compile(rf"\b(?:{LATER_DAY}|{LATER_LESSON})(?!\w)", re.IGNORECASE)
LATER = re.compile(
    rf"\b(?:{LATER_DAY}|{LATER_LESSON}|nächste\w*|kommende\w*|bis|an dem tag"
    r"|next|by|until|before|that day)(?!\w)",
    re.IGNORECASE,
)
TO_STUDENTS = re.compile(
    r"\b(?:ihr|euch|euer|eure\w*|du|bitte|jede\w?|alle|you|your|please|each|everybody|everyone)\b",
    re.IGNORECASE,
)
LANGUAGES_WITH_DATES = ("de", "en")


def asks_for_later(sentence: str) -> bool:
    return bool(TO_STUDENTS.search(sentence) and ANNOUNCED.search(sentence)) and not sentence.endswith("?")


def dates_in(sentence: str) -> set[str]:
    return {match.group().lower() for match in DATE.finditer(sentence)}
