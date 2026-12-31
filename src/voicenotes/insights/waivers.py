from __future__ import annotations

import re

from .corrections import only_objects

SEPARATOR = re.compile(r"[,;:](?!\d)|\s(?=(?:das|die|den|der) (?:müsst|muss|müssen|braucht) )", re.IGNORECASE)
CONTRAST = re.compile(r"(?P<comma>^|,)?\s*\b(?P<word>aber|sondern|but)\b", re.IGNORECASE)
NEGATION = re.compile(r"\b(?:nicht|nichts|kein\w*)\b", re.IGNORECASE)
SIDE_REMARK = re.compile(r"\s*(?:das|die|den|der|ihr) (?:müss|muss|brauch)", re.IGNORECASE)
END = r"(?=\s*(?:$|[.!?]))"
VOLUNTARY = re.compile(
    r"(?:und |and |nur |only )?(?:\bwer (?:möchte|will|mag)\b|\bwenn ihr (?:wollt|möchtet|mögt)\b"
    r"|\bif you (?:like|want|wish)\b(?! to\b| a\b))",
    re.IGNORECASE,
)
NOT_NEEDED = re.compile(
    r"\b(?:müsst|muss|musst|müssen|braucht|brauchst|brauchen|sollt)\b(?:(?!\b\w+n und\b).)*(?<!\bund )"
    r"\b(?:nicht(?! (?:nur|bloß|allein|erst|vor|vergessen|mehr als)\b)|nichts|kein\w*|niemand)\b"
    r"|\b(?:not|\w+n['’]t) (?:(?!only\b|just\b)\w+ )?(?:need|have to|has to)\b(?!.*\bmore than\b)"
    r"|\bneed(?:n['’]t| not)\b|\bno need\b|\b(?:no one|nobody) (?:needs|has to)\b"
    r"|\b(?:sollte\w*|wollte\w*|wär\w*|war\w*|hätte\w*|müsste\w*)\b.*\beigentlich\b"
    r"|\beigentlich\b.*\b(?:sollte\w*|wollte\w*|wär\w*|war\w*|hätte\w*|müsste\w*)\b"
    r"|\bwanted you to\b|\b(?:was|were|not|\w+n['’]t) (?:\w+ )?supposed to\b"
    r"|^(?:ihr|wir|du|you) (?:nicht|not)$",
    re.IGNORECASE,
)
OTHER_CLASS = r"(?<!\bmit der )\bparallelklasse\b|(?<!\bwith the )\bother class\b"
MENTIONS_OTHERS = re.compile(OTHER_CLASS, re.IGNORECASE)
ONLY_FOR_OTHERS = re.compile(
    r"(?!.*\b(?:auch|genauso|ebenfalls|also|too|as well)\b).*\b(?:nur|bloß|für|gilt|only|just|for)\b",
    re.IGNORECASE,
)
CONSEQUENCE = re.compile(
    r"\b(?:oder|sonst|or|otherwise)\b.*(?:\bcancell?ed\b|\bf(?:ällt|allen)\b.*\baus\b)", re.IGNORECASE
)
CANCELLED = re.compile(
    r"\b(?:müsst|muss|musst|braucht)\b.{0,80}\bnicht (?:mehr )?(?:zu )?"
    rf"(?:machen|tun|erledigen|bearbeiten|sein){END}"
    rf"|\b(?:not|\w+n['’]t) (?:need|have|has) to (?:do (?:it|that|this|them)|be done){END}"
    r"|(?<!\bnichts )(?<!\bnicht )\b(?:weg|aus)(?:ge)?lassen\b"
    rf"|\blass(?:en|t)\b(?!.*\b(?:nichts?|kein\w*)\b).*\b(?:weg|aus){END}"
    rf"|\bgestrichen\b|\b(?:streichen wir|wir streichen|ich streiche|streiche ich)\b(?!.*\ban{END})"
    rf"|\bkönnt ihr\b.*\bstreichen\b|\bf(?:ällt|allen)\b(?: aus\b|.*\baus{END})|\bentf(?:ällt|allen)\b"
    rf"|(?<!\bnicht )\bfreiwillig{END}|^freiwillig\b|\bkein muss\b"
    rf"|(?<!\bist )\bkeine hausaufgaben?\b|\bist keine hausaufgabe{END}|\bno homework\b"
    rf"|\bhab(?:t|en)\b.{{0,80}}\bnichts auf{END}|\bforget about\b"
    rf"|{OTHER_CLASS}"
    r"|(?:^|\b(?:can|may|could|will|we|we'll|let's|just|please) )skip\b"
    r"|(?<!\bnot )(?<!\bdon't )\bleave (?:\w+ ){0,3}out\b|\bcancell?ed\b|\bnot before\b"
    rf"|(?<!\bnot )\b(?:optional|voluntary){END}",
    re.IGNORECASE,
)
POINTS_BACK = re.compile(
    r"(?:die|das|den|der|it|that|those) (?:könn|kann|müss|muss|brauch|soll|f[aä]ll|lass|ist|sind|entf|streich"
    r"|haben|machen|can|is|are|was|were|does|do|you|we)",
    re.IGNORECASE,
)
EXPLAINS = re.compile(
    r"(?:die|das|den|der|it|that|those) (?:ist|sind|haben|machen|is|are|was|were|we)\b", re.IGNORECASE
)
LEAVES_OPEN = re.compile(r"(?:(?:die|das|den|der) )?(?:müsst|braucht) ihr (?:\w+ )?nicht$", re.IGNORECASE)
MEANS_EVERYTHING = re.compile(
    r"(?:das|it|that)\b|.*\bto do (?:it|that|this|them)$"
    r"|(?:müsst|braucht) ihr (?:\w+ )?nicht (?:mehr )?(?:zu )?\w+$",
    re.IGNORECASE,
)
TOPIC = re.compile(
    r"(?:die|das|der|den|the|eure\w*|aufgabe|nummer|seite|übung|number|exercise|question|page)\b"
    r"(?!.*\b(?:ihr|wir|ich|you|we|i|ist|sind|is|are)\b)",
    re.IGNORECASE,
)
FEWEST_WORDS = 3


def without_waived(sentence: str) -> str:
    parts = [_clauses(part) for part in _parts(sentence)]
    clauses = [clause for part in parts for clause in part]
    waived: set[int] = set()
    start = 0
    for part in parts:
        end = start + len(part)
        waived |= _voluntary(clauses, start, end) or _cancelled(clauses, start, end)
        start = end
    if not waived:
        return sentence
    if all(index in waived or EXPLAINS.match(clause) for index, clause in enumerate(clauses)):
        return ""
    text = ", ".join(
        clause
        for index, clause in enumerate(clauses)
        if index not in waived and not POINTS_BACK.match(clause)
    )
    return f"{text}." if len(text.split()) >= FEWEST_WORDS else sentence


def _parts(sentence: str) -> list[str]:
    parts = []
    start = 0
    for contrast in CONTRAST.finditer(sentence):
        before = sentence[start : contrast.start()]
        is_clear = contrast["comma"] is not None or contrast["word"].lower() != "aber"
        if not (is_clear or NEGATION.search(before) or SIDE_REMARK.match(sentence, contrast.end())):
            continue
        parts.append(before)
        start = contrast.end()
    return [*parts, sentence[start:]]


def _clauses(part: str) -> list[str]:
    pieces = [piece.strip(" .!") for piece in SEPARATOR.split(part)]
    return [piece for piece in pieces if piece and not only_objects(piece)]


def _voluntary(clauses: list[str], start: int, end: int) -> set[int]:
    for index in range(start, end):
        if match := VOLUNTARY.search(clauses[index]):
            governs_all = match.group() == clauses[index] and index == end - 1
            if governs_all and not {*clauses[start:index]} - {"nur"}:
                return set(range(end))
            return set(range(start if governs_all else index, end))
    return set()


def _cancelled(clauses: list[str], start: int, end: int) -> set[int]:
    cancelled: set[int] = set()
    for index in range(start, end):
        clause = CONSEQUENCE.sub("", clauses[index])
        cancels_task = bool(CANCELLED.search(clause))
        if not cancels_task and (not NOT_NEEDED.search(clause) or LEAVES_OPEN.match(clause)):
            continue
        means_everything = bool(MEANS_EVERYTHING.match(clause))
        points_back = means_everything or bool(POINTS_BACK.match(clause))
        names_topic = points_back and index > start and bool(TOPIC.match(clauses[index - 1]))
        if names_topic and index == 1 and not cancels_task:
            continue
        cancelled.add(index)
        if names_topic:
            cancelled.add(index - 1)
        elif points_back and cancels_task and index and not _tells_about_others(clause):
            cancelled |= set(range(index)) if means_everything else {index - 1}
    return cancelled


def _tells_about_others(clause: str) -> bool:
    return bool(MENTIONS_OTHERS.search(clause)) and not ONLY_FOR_OTHERS.match(clause)
