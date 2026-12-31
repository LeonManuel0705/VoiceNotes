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

COUNTED = (
    r"(?:\d+|ein(?:er|em)|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|vierzehn|ein paar|wenigen"
    r"|anderthalb|an?|one|two|three|four|five|six|seven|eight|nine|ten|a few)"
)
ORDINAL = (
    r"(?:(?:\w+und)?(?:zwanzig|dreißig)sten|\w*zehnten|ersten|zweiten|dritten|vierten|fünften|sechsten"
    r"|siebten|achten|neunten|elften|zwölften)"
)
ENGLISH_ORDINAL = r"(?:first|second|third|(?:\w+ty )?\w+th|(?:twenty|thirty)[ -](?:first|second|third))"
LATER_DAY = (
    rf"{WEEKDAY}|sonntag|{MONTH}(?!\s\d{{4}})|(?:über)?morgen|{ENGLISH_WEEKDAY}|sunday|tomorrow"
    r"|\d{1,2}(?:st|nd|rd|th)|(?:january|february|june|july|october|december)(?!\s\d{4})"
    r"|\d{1,2}\.\s?\d{1,2}\.(?!\w)|heute (?:nachmittag|abend)|tonight|this (?:afternoon|evening)|later today"
    rf"|in {COUNTED} (?:tag|woche|monat)(?:en|e|n)?|in {COUNTED} (?:day|week|month)s?"
    r"|ende (?:de[rs]|dieser|dieses) (?:woche|monats)|(?:the )?end of (?:the|this) (?:week|month|term)"
    r"|nach der schule|after school"
)
LATER_LESSON = (
    r"(?:(?:über)?nächste|kommende)[nrsm]? (?:stunde|woche|mal)|wochenende|ferien|zu ?hause|daheim"
    r"|hausaufgaben?|als ha|next (?:lesson|week|time)|week after next|weekend|at home|homework|deadline|due"
)
EXAM_AHEAD = (
    r"(?:für|vor) (?:die|eure|unsere|den|euren|unseren|das|der|dem) "
    r"(?:\w*klausur|\w*arbeit|\w*prüfung|\w*test|\w*kontrolle|abi\w*)"
    r"|(?:for|before) (?:the|your) (?:exam|test|quiz)s?"
)
ANNOUNCED = re.compile(rf"\b(?:{LATER_DAY}|{LATER_LESSON})(?!\w)", re.IGNORECASE)
LATER = re.compile(
    rf"\b(?:{LATER_DAY}|{LATER_LESSON}|{EXAM_AHEAD}|(?:über)?nächste\w*|kommende\w*|bis|an dem tag"
    rf"|am (?:nachmittag|abend)|nach (?:dem unterricht|der stunde)|(?:am|zum) {ORDINAL}"
    r"|(?:vor|nach|über|zu) (?:ostern|pfingsten|weihnachten)|(?:before|after|over) (?:easter|christmas)"
    rf"|on the {ENGLISH_ORDINAL}|in (?:march|may)(?!\s\d{{4}})|after (?:class|the lesson)"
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
