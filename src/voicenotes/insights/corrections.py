from __future__ import annotations

import re

from ..text.sentences import word_set
from .dates import DATE
from .exams import EXAM, OBJECTIONS, WRITING

ONLY_OBJECTIONS = re.compile(rf"{OBJECTIONS}[\s.!…]*", re.IGNORECASE)
OBJECTION_AT_START = re.compile(rf"{OBJECTIONS}[\s,.:;!…]+", re.IGNORECASE)
OBJECTION_INSIDE = re.compile(rf"[\s,.:;!…]+(?={OBJECTIONS})", re.IGNORECASE)
CLAUSE_END = re.compile(r"[,;:]")
LINKING_WORDS = word_set(
    "am bis zum den erst doch natürlich wir schreiben sie ihn es die der das ist on by until for we it is "
    "the in um uhr stunde ersten zweiten dritten vierten fünften sechsten ja "
    "okay gut genau also so halb eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf"
)
DEADLINE = re.compile(r"\b(?:bis|by|until)\s+(?:zum\s+)?$", re.IGNORECASE)
OTHER_DATE = re.compile(
    rf"\s*(?:(?:denn|weil|nicht|not|because)\s+)*(?:(?:am|bis|zum|on|by)\s+)?(?P<date>{DATE.pattern})",
    re.IGNORECASE,
)
CONFIRMS = re.compile(
    rf"\s*{OBJECTIONS}\s*[.!]?$"
    r"|.*\b(?:tut mir leid|mich (?:vertan|geirrt|verlesen|versprochen)|falsch|wrong"
    r"|(?:haben|sehen|treffen) wir uns(?!.*\bnicht\b)|reicht|genügt)\b",
    re.IGNORECASE,
)


def only_objects(sentence: str) -> bool:
    return bool(ONLY_OBJECTIONS.fullmatch(sentence))


def names_only_a_date(sentence: str) -> bool:
    if EXAM.search(sentence) or WRITING.search(sentence):
        return False
    others = re.sub(OBJECTIONS, " ", DATE.sub(" ", sentence), flags=re.IGNORECASE)
    return LINKING_WORDS.issuperset(re.findall(r"\w+", others.lower()))


def corrected_date(sentence: str, said: str) -> re.Match[str] | None:
    objection = OBJECTION_AT_START.match(sentence)
    date = DATE.search(sentence, objection.end()) if objection else None
    if objection is None or date is None or sentence.endswith("?"):
        return None
    before = sentence[objection.end() : date.start()]
    after, *additions = CLAUSE_END.split(sentence[date.end() :])
    if not _only_links(f"{before} {after}"):
        return None
    is_deadline = bool(DEADLINE.search(before))
    was_deadline = any(DEADLINE.search(said[: earlier.start()]) for earlier in DATE.finditer(said))
    if is_deadline and not was_deadline and (EXAM.search(said) or WRITING.search(said)):
        return None
    unclear = next((addition for addition in additions if not _only_links(addition)), "")
    return date if not unclear or _confirms(unclear, date.group(), said) else None


def _confirms(addition: str, date: str, said: str) -> bool:
    if CONFIRMS.match(addition):
        return True
    other = OTHER_DATE.match(addition)
    if other is None:
        return False
    if other["date"].lower() == date.lower():
        return _only_links(DATE.sub(" ", addition))
    return other["date"].lower() in said.lower()


def _only_links(text: str) -> bool:
    words = re.findall(r"\w+", EXAM.sub(" ", text).lower())
    return all(word.isdigit() or word in LINKING_WORDS for word in words)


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
    date = corrected_date(correction, sentence[: inside.start()])
    before = with_date(sentence[: inside.start()], date.group()) if date else None
    return before + correction[date.end() :] if before and date else sentence
