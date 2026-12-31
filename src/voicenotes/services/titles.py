from __future__ import annotations

import unicodedata
from datetime import datetime
from pathlib import PurePosixPath

MONTHS = {
    "de": [
        "Januar",
        "Februar",
        "März",
        "April",
        "Mai",
        "Juni",
        "Juli",
        "August",
        "September",
        "Oktober",
        "November",
        "Dezember",
    ],
    "en": [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ],
}
LONGEST_TITLE = 200


def recording_title(moment: datetime, language: str, folder: str | None = None) -> str:
    month = MONTHS[language][moment.month - 1]
    if language == "de":
        return f"{folder or 'Aufnahme'}, {moment.day}. {month}"
    return f"{folder or 'Recording'}, {month} {moment.day}"


def file_title(name: str) -> str:
    base = PurePosixPath(unicodedata.normalize("NFC", name).replace("\\", "/")).name
    printable = "".join(sign if sign.isprintable() else " " for sign in base)
    stem = PurePosixPath(printable.strip() or "Audio").stem.strip()
    return stem[:LONGEST_TITLE].strip() or "Audio"


def file_suffix(name: str) -> str:
    suffix = PurePosixPath(name.replace("\\", "/")).suffix.lower()
    return suffix if suffix[1:].isascii() and suffix[1:].isalnum() and len(suffix) <= 6 else ""
