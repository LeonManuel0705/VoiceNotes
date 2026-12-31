from __future__ import annotations

import re

CONTRAST = re.compile(r"(?:^|,)\s*(?:aber|sondern)\b|\bbut\b", re.IGNORECASE)
SEPARATOR = re.compile(r"[,;:](?!\d)")
END = r"(?=\s*(?:$|[.!?]))"
VOLUNTARY = re.compile(
    r"(?:und |and )?(?:\bwer (?:möchte|will|mag)\b|\bwenn ihr (?:wollt|möchtet|mögt)\b"
    r"|\bif you (?:like|want|wish)\b(?! to\b| a\b))",
    re.IGNORECASE,
)
CANCELLED = re.compile(
    r"\b(?:müsst|muss|musst|braucht|brauchst|sollt)\b(?:(?!\b\w+n und\b).)*(?<!\bund )"
    r"\b(?:nicht(?! (?:nur|bloß|allein|erst|vor|vergessen|mehr als)\b)|nichts|kein\w*|niemand)\b"
    r"|\b(?:not|\w+n['’]t) (?:(?!only\b|just\b)\w+ )?(?:need|have to|has to)\b(?!.*\bmore than\b)"
    r"|\bneed(?:n['’]t| not)\b|\bno need\b|\b(?:no one|nobody) (?:needs|has to)\b"
    rf"|\b(?:weg|aus)(?:ge)?lassen\b|\blass(?:en|t)\b.*\b(?:weg|aus){END}"
    rf"|\bgestrichen\b|\b(?:streichen wir|wir streichen|ich streiche|streiche ich)\b(?!.*\ban{END})"
    rf"|\bkönnt ihr\b.*\bstreichen\b|\bf(?:ällt|allen)\b(?: aus\b|.*\baus{END})|\bentf(?:ällt|allen)\b"
    rf"|(?<!\bnicht )\bfreiwillig{END}|^freiwillig\b|\bkein muss\b"
    rf"|\bkeine hausaufgaben?\b|\bno homework\b|\bnichts auf{END}|\bforget about\b"
    r"|\b(?:sollte\w*|wollte\w*|wär\w*|war\w*|hätte\w*|müsste\w*)\b.*\beigentlich\b"
    r"|\beigentlich\b.*\b(?:sollte\w*|wollte\w*|wär\w*|war\w*|hätte\w*|müsste\w*)\b"
    r"|(?<!\bmit der )\bparallelklasse\b|(?<!\bwith the )\bother class\b"
    r"|(?:^|\b(?:can|may|could|will|we|we'll|let's|just|please) )skip\b"
    r"|(?<!\bnot )(?<!\bdon't )\bleave (?:\w+ ){0,3}out\b|\bcancell?ed\b|\bnot before\b|\bwanted you to\b"
    rf"|(?<!\bnot )\b(?:optional|voluntary){END}"
    r"|\b(?:was|were|not|\w+n['’]t) (?:\w+ )?supposed to\b",
    re.IGNORECASE,
)
POINTS_BACK = re.compile(
    r"(?:die|das|den|der|it|that|those) (?:könn|kann|müss|muss|brauch|soll|f[aä]ll|lass|ist|sind|entf|streich"
    r"|haben|machen|can|is|are|was|were|you|we)",
    re.IGNORECASE,
)
MEANS_EVERYTHING = re.compile(r"(?:das|it|that)\b", re.IGNORECASE)
FEWEST_WORDS = 3


def without_waived(sentence: str) -> str:
    parts = [_clauses(part) for part in CONTRAST.split(sentence)]
    clauses = [clause for part in parts for clause in part]
    waived: set[int] = set()
    start = 0
    for part in parts:
        end = start + len(part)
        waived |= _voluntary(clauses, start, end) or _cancelled(clauses, start, end)
        start = end
    if not waived:
        return sentence
    text = ", ".join(
        clause
        for index, clause in enumerate(clauses)
        if index not in waived and not POINTS_BACK.match(clause)
    )
    return f"{text}." if len(text.split()) >= FEWEST_WORDS else ""


def _clauses(part: str) -> list[str]:
    return [clause for piece in SEPARATOR.split(part) if (clause := piece.strip(" .!"))]


def _voluntary(clauses: list[str], start: int, end: int) -> set[int]:
    for index in range(start, end):
        if match := VOLUNTARY.search(clauses[index]):
            governs_all = match.group() == clauses[index] and index == end - 1
            return set(range(start if governs_all else index, end))
    return set()


def _cancelled(clauses: list[str], start: int, end: int) -> set[int]:
    cancelled: set[int] = set()
    for index in range(start, end):
        if CANCELLED.search(clauses[index]):
            cancelled.add(index)
            if POINTS_BACK.match(clauses[index]):
                cancelled |= set(range(index)) if MEANS_EVERYTHING.match(clauses[index]) else {index - 1}
    return cancelled
