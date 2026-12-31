from __future__ import annotations

import re

CONTRAST = re.compile(r"\b(?:aber|sondern|but)\b", re.IGNORECASE)
SEPARATOR = re.compile(r"[,;:](?!\d)")
END = r"(?=\s*(?:$|[.!?]))"
VOLUNTARY = re.compile(
    r"(?:und |and )?(?:\bwer (?:möchte|will|mag)\b|\bwenn ihr (?:wollt|möchtet|mögt)\b"
    r"|\bif you (?:like|want|wish)\b(?! to\b| a\b))",
    re.IGNORECASE,
)
CANCELLED = re.compile(
    r"\b(?:müsst|muss|musst|braucht|brauchst|sollt)\b(?:(?!\b\w+n und\b).)*(?<!\bund )"
    r"\b(?:nicht(?! (?:nur|bloß|allein|erst|vor|vergessen|mehr als)\b)|kein\w*|niemand)\b"
    r"|\b(?:not|\w+n['’]t) (?:(?!only\b|just\b)\w+ )?(?:need|have to|has to)\b(?!.*\bmore than\b)"
    r"|\bneed(?:n['’]t| not)\b|\bno need\b|\b(?:no one|nobody) (?:needs|has to)\b"
    rf"|\b(?:weg|aus)(?:ge)?lassen\b|\blass(?:en|t)\b.*\b(?:weg|aus){END}"
    rf"|\bgestrichen\b|\b(?:streichen wir|wir streichen|ich streiche|streiche ich)\b(?!.*\ban{END})"
    rf"|\bkönnt ihr\b.*\bstreichen\b|\bf(?:ällt|allen)\b(?: aus\b|.*\baus{END})|\bentf(?:ällt|allen)\b"
    rf"|(?<!\bnicht )\bfreiwillig{END}|^freiwillig\b|\bkein muss\b"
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
FEWEST_WORDS = 3


def without_waived(sentence: str) -> str:
    parts = [_clauses(part) for part in CONTRAST.split(sentence)]
    valid = [_valid_clauses(part) for part in parts]
    if valid == parts:
        return sentence
    text = ", ".join(clause for part in valid for clause in part)
    return f"{text}." if len(text.split()) >= FEWEST_WORDS else ""


def _clauses(part: str) -> list[str]:
    return [clause for piece in SEPARATOR.split(part) if (clause := piece.strip(" .!"))]


def _valid_clauses(clauses: list[str]) -> list[str]:
    for position, clause in enumerate(clauses):
        if match := VOLUNTARY.search(clause):
            governs_all = match.group() == clause and position == len(clauses) - 1
            return [] if governs_all else clauses[:position]
    cancelled = {index for index, clause in enumerate(clauses) if CANCELLED.search(clause)}
    if not cancelled:
        return clauses
    pointing = {index for index, clause in enumerate(clauses) if POINTS_BACK.match(clause)}
    meant = {index - 1 for index in cancelled & pointing}
    return [clause for index, clause in enumerate(clauses) if index not in cancelled | pointing | meant]
