from __future__ import annotations

import re
from collections.abc import Sequence

from ..text.sentences import word_set
from .dates import DAY, WEEKDAY, dates_in

WRITING = re.compile(r"\b(?:wir\s+schreiben|schreiben\s+wir)\b", re.IGNORECASE)
WHEN = re.compile(
    rf"\bam\s+{DAY}"
    rf"|\b(?:am\s+)?(?:(?:nächsten|kommenden|diesen)\s+)?{WEEKDAY}\b(?:\s+den\s+{DAY})?",
    re.IGNORECASE,
)
TODAY = re.compile(
    rf"\bwir\s+schreiben\s+(?:(?:heute|jetzt|nun|also|nämlich)\s+)*(?:{WEEKDAY},?\s+)?den\s+{DAY}",
    re.IGNORECASE,
)
YEAR = re.compile(r"\b\d{4}\b")
EXAM = re.compile(
    r"\b(?:(?:die|den|eine|einen|unsere|unseren|eure|euren)\s+)?"
    r"(?:(?:nächste|erste|zweite|kleine|kurze)n?\s+)?"
    r"(?:(?:klassen|schul|kurs)?arbeit|\w*klausur|(?:kurz|vokabel)?test|\w*prüfung|\w*kontrolle|vorabi)\b",
    re.IGNORECASE,
)
OTHER_WORDS = word_set(
    "aber also am an auch bis dann dem denn der doch erst ferien im in ja jetzt nach nämlich noch nun "
    "schon so stunde stunden uhr um und von vor wieder übrigens "
    "ersten zweiten dritten vierten fünften sechsten siebten"
)
FILLER = r"(?:ach|oh|äh|ähm|uh|um|also|ja)"
OBJECTION = (
    r"(?:nein|nee|quatsch|falsch|stimmt nicht|entschuldigung|entschuldigt|verzeihung|sorry|pardon|moment"
    r"|stopp|ich meine|ich meinte|besser gesagt|no|wait|actually|i mean|i meant)"
)
OBJECTIONS = rf"(?:{FILLER}[\s,.:;!]+)*{OBJECTION}\b(?:[\s,.:;!]+(?:{FILLER}|{OBJECTION})\b)*"
INTRODUCING_WORDS = OTHER_WORDS | word_set(
    "achtung alle auf aufpassen aufschreiben bitte das dazu den denkt dran daran ein erinnerung etwas euch "
    "euer fest gut heft hört ihr ist kalender klar kurz leute lieben mal merken merkt notieren notiert okay "
    "passt schreibt sicher steht tragt wichtig wie wisst zu zur"
)
UNSURE = re.compile(
    r"\b(?:dach\w+|denke|glaub\w*|mein(?:e|t|te|ten)|gehört|hörte|sag\w*|gesagt|erzähl\w*|behaupt\w*"
    r"|angeblich|anscheinend|offenbar|vielleicht|wahrscheinlich|vermut\w*|eventuell|möglich\w*|wohl|wenn|falls|sofern|ob"
    r"|außer|sonst|h(?:ie|ei)ßt?|hoff\w*|schätz\w*|schein\w*|könnte\w*|würde\w*|hätte\w*|wäre\w*|wollte\w*"
    r"|sollte\w*|oder|nicht|kein\w*|nein|doch|laut|gelesen|stand|plan\w*|geplant|angenommen|irgend\w*)\b",
    re.IGNORECASE,
)
DOUBTED = re.compile(
    rf"(?<!\boh )\b{OBJECTION}\b"
    r"|\b(?:stimmt (?:\w+ )?nicht|doch nicht|vertan|verwechselt|versprochen|korrigiere|verschoben|verschieben"
    r"|verlegt|fällt aus|parallelklasse|andere[nr]? (?:gruppe|klasse|kurs))\b",
    re.IGNORECASE,
)


def announces_exam(sentence: str) -> bool:
    if sentence.endswith("?") or YEAR.search(sentence) or _only_tells_the_date(sentence):
        return False
    return _announcing_clause(_clauses(sentence)) is not None


def is_certain(sentence: str, following: Sequence[str]) -> bool:
    clauses = _clauses(sentence)
    announcing = _announcing_clause(clauses)
    if announcing is None or len(dates_in(sentence)) > 1:
        return False
    introduction = re.sub(OBJECTIONS, " ", " ".join(clauses[:announcing]), flags=re.IGNORECASE)
    addition = " ".join(clauses[announcing + 1 :])
    return (
        _uses_only(introduction, INTRODUCING_WORDS)
        and not UNSURE.search(addition)
        and not any(DOUBTED.search(answer) for answer in following if not answer.endswith("?"))
    )


def _clauses(sentence: str) -> list[str]:
    return re.split(r"[,;:]", sentence)


def _only_tells_the_date(sentence: str) -> bool:
    return bool(TODAY.search(sentence)) and not EXAM.search(sentence)


def _announcing_clause(clauses: Sequence[str]) -> int | None:
    for index, clause in enumerate(clauses):
        if WRITING.search(clause) and WHEN.search(clause):
            rest = EXAM.sub(" ", WHEN.sub(" ", WRITING.sub(" ", clause)))
            return index if _uses_only(rest, OTHER_WORDS) else None
    return None


def _uses_only(text: str, words: frozenset[str]) -> bool:
    return all(word.isdigit() or word in words for word in re.findall(r"\w+", text.lower()))
