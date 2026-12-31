from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

SNIPPET_LENGTH = 140
SNIPPET_LEAD = 40
SHORTEST_FRAGMENT = 3

WORD = re.compile(r"[^\W_]+")
SPELLED_UMLAUT = re.compile(r"(?<![aeoq])([aou])e", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Term:
    spellings: tuple[str, ...]
    whole: bool

    @classmethod
    def read(cls, word: str, *, last: bool) -> Term:
        written = word.replace("ß", "ss").replace("ẞ", "SS")
        short = len(word) < SHORTEST_FRAGMENT
        spellings = [written]
        without_e = SPELLED_UMLAUT.sub(r"\1", written)
        if without_e != written and len(without_e) >= SHORTEST_FRAGMENT:
            spellings.append(without_e)
        return cls(tuple(spellings), whole=short and not last)

    @property
    def start(self) -> str:
        ending = "" if self.whole else " *"
        return either(f'"{spelling}"{ending}' for spelling in self.spellings)

    @property
    def fragment(self) -> str:
        return either(f'"{spelling}"' for spelling in self.spellings)


def either(options: Iterable[str]) -> str:
    return f"({' OR '.join(options)})"


@dataclass(frozen=True, slots=True)
class Query:
    long: tuple[Term, ...]
    short: tuple[Term, ...]

    @classmethod
    def read(cls, text: str) -> Query:
        words = WORD.findall(unicodedata.normalize("NFC", text))
        long, short = [], []
        for place, word in enumerate(words, start=1):
            kind = short if len(word) < SHORTEST_FRAGMENT else long
            kind.append(Term.read(word, last=place == len(words)))
        return cls(tuple(long), tuple(short))

    @property
    def terms(self) -> tuple[Term, ...]:
        return self.long + self.short


def make_snippet(text: str, query: Query) -> str:
    text = unicodedata.normalize("NFC", text)
    if len(text) <= SNIPPET_LENGTH:
        return text
    hit = first_hit(text, query)
    begin = 0 if hit <= SNIPPET_LEAD else text.rfind(" ", 0, hit - SNIPPET_LEAD + 1) + 1
    end = len(text)
    if begin + SNIPPET_LENGTH < end:
        space = text.rfind(" ", begin, begin + SNIPPET_LENGTH)
        end = space if space > hit else begin + SNIPPET_LENGTH
    return ("… " if begin else "") + text[begin:end] + (" …" if end < len(text) else "")


def first_hit(text: str, query: Query) -> int:
    letters = [(fold(sign), place) for place, sign in enumerate(text)]
    folded = "".join(letter for letter, _ in letters)
    places = [place for letter, place in letters for _ in letter]
    starts = "|".join(fold(spelling) for term in query.terms for spelling in term.spellings)
    inside = "|".join(fold(spelling) for term in query.long for spelling in term.spellings)
    found = re.search(rf"(?<![^\W_])(?:{starts})", folded) or (inside and re.search(inside, folded))
    return places[found.start()] if found else 0


def fold(text: str) -> str:
    letters = (unicodedata.normalize("NFD", sign)[0].lower() for sign in text)
    return "".join(letters).replace("ß", "ss")
