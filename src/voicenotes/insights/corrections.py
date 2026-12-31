from __future__ import annotations

import re

from ..text.sentences import word_set
from .dates import DATE
from .exams import EXAM, OBJECTIONS

ONLY_OBJECTIONS = re.compile(rf"{OBJECTIONS}[\s.!…]*", re.IGNORECASE)
OBJECTION_AT_START = re.compile(rf"{OBJECTIONS}[\s,.:;!…]+", re.IGNORECASE)
OBJECTION_INSIDE = re.compile(rf"[\s,.:;!…]+(?={OBJECTIONS})", re.IGNORECASE)
LINKING_WORDS = word_set(
    "am bis zum den erst doch natürlich wir schreiben sie ihn es die der das ist on by until for we it is the"
)


def only_objects(sentence: str) -> bool:
    return bool(ONLY_OBJECTIONS.fullmatch(sentence))


def corrected_date(sentence: str) -> re.Match[str] | None:
    objection = OBJECTION_AT_START.match(sentence)
    dates = list(DATE.finditer(sentence))
    if objection is None or len(dates) != 1 or sentence.endswith("?"):
        return None
    others = f"{sentence[objection.end() : dates[0].start()]} {sentence[dates[0].end() :]}"
    words = re.findall(r"\w+", EXAM.sub(" ", others).lower())
    return dates[0] if LINKING_WORDS.issuperset(words) else None


def with_date(sentence: str, date: str) -> str | None:
    dates = list(DATE.finditer(sentence))
    if len(dates) != 1:
        return None
    return sentence[: dates[0].start()] + date + sentence[dates[0].end() :]


def settled(sentence: str) -> str:
    inside = OBJECTION_INSIDE.search(sentence)
    if inside is None:
        return sentence
    correction = sentence[inside.end() :]
    date = corrected_date(correction)
    before = with_date(sentence[: inside.start()], date.group()) if date else None
    return before + correction[date.end() :] if before and date else sentence
