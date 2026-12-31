from __future__ import annotations

from collections.abc import Sequence
from statistics import fmean

from ..types import Word


def spread(parts: Sequence[str], source: Sequence[Word]) -> list[Word]:
    if len(parts) == len(source):
        return [
            Word(word.start, word.end, part, word.confidence)
            for part, word in zip(parts, source, strict=True)
        ]
    start, end = source[0].start, source[-1].end
    confidence = fmean(word.confidence for word in source)
    total = sum(len(part) for part in parts)
    words: list[Word] = []
    done = 0
    for part in parts:
        begin = start + (end - start) * done / total
        done += len(part)
        words.append(Word(begin, start + (end - start) * done / total, part, confidence))
    return words
