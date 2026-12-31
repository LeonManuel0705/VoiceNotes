from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from functools import partial

from ..types import Word
from .sentences import CLOSERS, ELLIPSES, bare, is_sentence_end, word_set

MARKS = r"([.,!?…;:-]*)"
HESITATION = re.compile(rf"([äö]+h+m*|e+h+m+|u+h+m+|e+rm+){MARKS}", re.IGNORECASE)
ENGLISH_HESITATION = re.compile(rf"(u+h+|u+m+){MARKS}", re.IGNORECASE)
THINKING = re.compile(rf"(h+m+){MARKS}", re.IGNORECASE)
UMLAUT = re.compile(r"[äöüß]", re.IGNORECASE)
GERMAN_WORDS = word_set(
    "der das den dem des und oder aber nicht kein keine keinen ich du er sie es wir ihr ist sind sein wird "
    "werden wurde wurden hat haben hatte kann können könnt konnte muss müssen müsst soll sollen darf dürfen "
    "mich dich sich uns euch mir dir ihm ihn ihnen mein meine dein deine ihre unser eure eine einen einem "
    "einer eines ein mit für von vom zu zum zur auf aus bei beim nach vor über unter durch gegen ohne im ins "
    "wie wenn weil dass ob als auch noch nur schon mal dann denn doch ja nein jetzt hier heute morgen wieder "
    "immer sehr mehr viel alle alles diese dieser dieses diesen wer wo warum geht gibt macht machen machst "
    "kommt sagt uhr bitte genau"
)
ENGLISH_WORDS = word_set(
    "the of to and are were be been this that these those it its he she they you your my his their our who "
    "when where why how with from for by at on or but if then than there here have has had does did can "
    "could would should might must I I'm I've it's that's don't we we're them me him about into which "
    "because just like think know very really some any now one two yes no okay is what"
)
ENOUGH_ENGLISH = 2


Finder = Callable[[Sequence[Word], Sequence[str], int], re.Match[str] | None]


def drop_hesitations(words: Sequence[Word], *, english: bool) -> list[Word]:
    return _without(_without(words, _find_hesitation), partial(_find_english_hesitation, english=english))


def _without(words: Sequence[Word], find: Finder) -> list[Word]:
    tokens = [word.text for word in words]
    result: list[Word] = []
    for index, word in enumerate(words):
        match = find(result, tokens, index)
        if match is None or match.group(1).isupper():
            result.append(word)
            continue
        marks = match.group(2)
        if result and marks[-1:] in {".", "!", "?"} and not marks.endswith(ELLIPSES):
            last = result[-1]
            if last.text[-1] not in ".!?…":
                result[-1] = Word(last.start, last.end, last.text.rstrip(",;:") + marks[-1], last.confidence)
    return result


def _find_hesitation(kept: Sequence[Word], tokens: Sequence[str], index: int) -> re.Match[str] | None:
    thinks = _is_inside_sentence(kept, tokens, index)
    return HESITATION.fullmatch(tokens[index]) or (THINKING.fullmatch(tokens[index]) if thinks else None)


def _find_english_hesitation(
    kept: Sequence[Word], tokens: Sequence[str], index: int, *, english: bool
) -> re.Match[str] | None:
    match = ENGLISH_HESITATION.fullmatch(tokens[index])
    if match is None or (english and match.group(1).lower() != "um"):
        return match
    return match if _is_spoken_in_english(kept, tokens, index, english) else None


def _is_inside_sentence(kept: Sequence[Word], tokens: Sequence[str], index: int) -> bool:
    if not kept or index + 1 == len(tokens) or kept[-1].text[-1:].isdigit():
        return False
    nearby = [*(word.text for word in kept[-2:]), tokens[index]]
    return not is_sentence_end(nearby, len(nearby) - 2)


def _is_spoken_in_english(kept: Sequence[Word], tokens: Sequence[str], index: int, english: bool) -> bool:
    start, end = _sentence_around(tokens, index)
    spoken = [bare(token).replace("’", "'") for token in tokens[start:end]]
    if any(word.lower() in GERMAN_WORDS or UMLAUT.search(word) for word in spoken):
        return False
    evidence = sum(word in ENGLISH_WORDS for word in spoken)
    begins = not kept or kept[-1].text.rstrip(CLOSERS)[-1:] in {*",;:.!?…"}
    if begins and tokens[index][-1] in ",.!?…":
        return english or evidence > 0
    return evidence >= ENOUGH_ENGLISH


def _sentence_around(tokens: Sequence[str], index: int) -> tuple[int, int]:
    start, end = index, index + 1
    while start and not is_sentence_end(tokens, start - 1):
        start -= 1
    while end < len(tokens) and not is_sentence_end(tokens, end - 1):
        end += 1
    return start, end
