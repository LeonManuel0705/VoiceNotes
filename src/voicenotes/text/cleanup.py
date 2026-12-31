from __future__ import annotations

import re
from collections.abc import Sequence

from ..types import Word
from .hesitations import drop_hesitations
from .options import DEFAULT_OPTIONS, TextOptions
from .sentences import ELLIPSES, OPENERS, is_sentence_end
from .timing import spread

ADDRESS = re.compile(r"://|^[^\s@]+@[^\s@]+\.\w|^[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}(?:[/:?#]|$)", re.IGNORECASE)
EDGES = "\"'“”„‚‘’»«()[]{}.,;:!?…"
MARKS_ONLY = re.compile(r"[,;:!?.]+")
CLOSING_ONLY = re.compile(r"[)\]}”][,;:!?.]*")
OPENING_ONLY = re.compile(r"[(\[{„‚¿¡]+")
QUOTE_ONLY = re.compile(r"[\"“»«][,;:!?.]*")
GLUED_MARK = re.compile(r"(?<=[^\W\d_])([,;!?]+)(?=[^\W\d_]{2})")
LEADING_MARK = re.compile(r"^([,;!?]+)(?=[^\W\d_])")
PLAIN_WORD = re.compile(r"[^\W\d_]{2,}(?:[-'’][^\W\d_]+)*")


def clean(text: str, language: str | None = None, options: TextOptions = DEFAULT_OPTIONS) -> str:
    words = [Word(float(index), index + 1.0, token) for index, token in enumerate(text.split())]
    return " ".join(word.text for word in tidy(words, language, options))


def is_address(token: str) -> bool:
    return bool(ADDRESS.search(token.strip(EDGES)))


def base_language(language: str | None) -> str:
    return (language or "").replace("_", "-").split("-")[0].lower()


def tidy(
    words: Sequence[Word],
    language: str | None = None,
    options: TextOptions = DEFAULT_OPTIONS,
    *,
    begins_sentence: bool = True,
) -> list[Word]:
    english = base_language(language) == "en"
    result = _attach_marks(_split_words(words))
    if options.drop_hesitations:
        result = drop_hesitations(result, english=english)
    return _capitalise(result, begins_sentence, english=english)


def _split_words(words: Sequence[Word]) -> list[Word]:
    result: list[Word] = []
    for word in words:
        parts = [part for token in word.text.split() for part in _split_token(token)]
        if parts:
            result.extend(spread(parts, [word]))
    return result


def _split_token(token: str) -> list[str]:
    if is_address(token):
        return [token]
    return GLUED_MARK.sub(r"\1 ", LEADING_MARK.sub(r"\1 ", token)).split()


def _attach_marks(words: Sequence[Word]) -> list[Word]:
    result: list[Word] = []
    pending: list[Word] = []
    for index, word in enumerate(words):
        following = words[index + 1].text if index + 1 < len(words) else ""
        before = "".join(item.text for item in (*result, *pending)) if QUOTE_ONLY.fullmatch(word.text) else ""
        if _opens(word.text, before) and following:
            pending.append(word)
        elif _closes(word.text) and (not pending or MARKS_ONLY.fullmatch(word.text)):
            if not result:
                continue
            if not pending and _joins_numbers(result[-1].text, word.text, following):
                result.append(word)
            else:
                result[-1] = _append(result[-1], word)
        else:
            text = "".join(item.text for item in pending) + word.text
            result.append(Word(word.start, word.end, text, word.confidence))
            pending = []
    return result


def _opens(token: str, before: str) -> bool:
    if OPENING_ONLY.fullmatch(token):
        return True
    if len(token) > 1 or not QUOTE_ONLY.fullmatch(token):
        return False
    if token == '"':
        return before.count('"') % 2 == 0
    if token == "“":
        return before.count("„") <= before.count("“")
    return (before.count("»") + before.count("«")) % 2 == 0


def _closes(token: str) -> bool:
    if any(ellipsis in token for ellipsis in ELLIPSES):
        return False
    return bool(MARKS_ONLY.fullmatch(token) or CLOSING_ONLY.fullmatch(token) or QUOTE_ONLY.fullmatch(token))


def _joins_numbers(previous: str, mark: str, following: str) -> bool:
    return len(mark) == 1 and mark in ".,:" and previous[-1:].isdigit() and following[:1].isdigit()


def _append(word: Word, mark: Word) -> Word:
    text = word.text if word.text.endswith(mark.text) else word.text + mark.text
    return Word(word.start, word.end, text, word.confidence)


def _capitalise(words: Sequence[Word], begins_sentence: bool, *, english: bool) -> list[Word]:
    tokens = [word.text for word in words]
    result: list[Word] = []
    begins = begins_sentence
    for index, word in enumerate(words):
        text = _with_capital(word.text, english) if begins else word.text
        result.append(Word(word.start, word.end, text, word.confidence))
        begins = is_sentence_end(tokens, index)
    return result


def _with_capital(token: str, english: bool) -> str:
    core = token.lstrip(OPENERS)
    if token[:1] in "'’" or not core:
        return token
    word = core.rstrip(EDGES)
    if not word.islower() or not (PLAIN_WORD.fullmatch(word) or (english and word in {"a", "i"})):
        return token
    return token[: len(token) - len(core)] + core[0].upper() + core[1:]
