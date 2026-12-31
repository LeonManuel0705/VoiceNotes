from __future__ import annotations

import re

from ..text.sentences import word_set
from .dates import DATE
from .exams import EXAM, OBJECTIONS, WRITING

ONLY_OBJECTIONS = re.compile(rf"{OBJECTIONS}[\s.!…]*", re.IGNORECASE)
OBJECTION_AT_START = re.compile(rf"{OBJECTIONS}[\s,.:;!…]+", re.IGNORECASE)
OBJECTION_INSIDE = re.compile(rf"[\s,.:;!…]+(?={OBJECTIONS})", re.IGNORECASE)
LINKING_WORDS = word_set(
    "am bis zum den erst doch natürlich wir schreiben sie ihn es die der das ist on by until for we it is the"
)


def only_objects(sentence: str) -> bool:
    return bool(ONLY_OBJECTIONS.fullmatch(sentence))


def names_only_a_date(sentence: str) -> bool:
    if EXAM.search(sentence) or WRITING.search(sentence):
        return False
    others = re.sub(OBJECTIONS, " ", DATE.sub(" ", sentence), flags=re.IGNORECASE)
    return LINKING_WORDS.issuperset(re.findall(r"\w+", others.lower()))


def corrected_date(sentence: str) -> re.Match[str] | None:
    objection = OBJECTION_AT_START.match(sentence)
    date = DATE.search(sentence, objection.end()) if objection else None
    if objection is None or date is None or sentence.endswith("?"):
        return None
    after = re.split(r"[,;:]", sentence[date.end() :])[0]
    others = f"{sentence[objection.end() : date.start()]} {after}"
    words = re.findall(r"\w+", EXAM.sub(" ", others).lower())
    return date if LINKING_WORDS.issuperset(words) else None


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
