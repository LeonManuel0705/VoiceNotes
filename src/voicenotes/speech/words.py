from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from ..types import Word

SHORTEST_WORD = 0.04


@dataclass(frozen=True, slots=True)
class Token:
    text: str
    start: float
    end: float
    confidence: float


@dataclass(slots=True)
class _Draft:
    tokens: list[Token] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "".join(token.text for token in self.tokens).strip()

    def finish(self) -> Word:
        spoken = [token for token in self.tokens if any(letter.isalnum() for letter in token.text)]
        measured = spoken or self.tokens
        start = measured[0].start
        return Word(
            start=start,
            end=max(measured[-1].end, start + SHORTEST_WORD),
            text=self.text,
            confidence=min(token.confidence for token in measured),
        )


def is_control(text: str) -> bool:
    return text.startswith("<") and text.endswith(">") and len(text) > 2


def merge_tokens(tokens: Iterable[Token]) -> tuple[Word, ...]:
    words: list[Word] = []
    draft = _Draft()
    for token in tokens:
        if is_control(token.text):
            continue
        if token.text.startswith(" ") and draft.text:
            words.append(draft.finish())
            draft = _Draft()
        draft.tokens.append(token)
    if draft.text:
        words.append(draft.finish())
    return tuple(_attach_marks(words))


def _attach_marks(words: Iterable[Word]) -> list[Word]:
    joined: list[Word] = []
    for word in words:
        lone_mark = all(letter in ".,!?;:…" for letter in word.text)
        if lone_mark and joined:
            before = joined[-1]
            joined[-1] = Word(before.start, before.end, before.text + word.text, before.confidence)
        else:
            joined.append(word)
    return joined
