from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterator, Sequence
from difflib import SequenceMatcher
from statistics import fmean

from ..types import Word
from .language import KNOWN, detect_language

SPOKEN_ENGLISH = (
    "i'm i'll i've i'd it's that's don't doesn't didn't can't won't isn't you're we're they're what's "
    "let's there's he's she's yeah yes oh okay sorry thank thanks please just like think know mean see "
    "look get got go going gonna want say said did done make made take really right very much more some "
    "any other then than them these those when where who why how because people time thing things good "
    "bad great nice time first new lot little bit idea way would could should had him her us me our out "
    "down two into over after before through many most such only own same too back even still every "
    "never always something anything nothing able"
)
EVERYDAY_ENGLISH = KNOWN["en"] | frozenset(SPOKEN_ENGLISH.split())
FEWEST_WORDS = 2
PHRASE_BREAK = 1.0
SENTENCE_ENDS = (".", "?", "!", "…")
UNSURE = 0.55
UNSURE_NEIGHBOUR = 0.75
SURE = 0.8
LEAST_CONFIDENCE = 1e-4
COMPANY_WITHIN = 10.0
ENOUGH_COMPANY = 2
AGREEMENT = 0.5

ListenAlone = Callable[[float, float], Sequence[Word]]


def surely_spoken_language(words: Sequence[Word]) -> str | None:
    return detect_language(" ".join(word.text for word in words if word.confidence >= SURE))


def without_invented(words: Sequence[Word], listen_alone: ListenAlone, home: str | None) -> list[Word]:
    if home == "en" or home not in KNOWN:
        return list(words)
    native = KNOWN[home]
    english = EVERYDAY_ENGLISH - native
    surely_english = [word for word in words if word.confidence >= SURE and _plain(word.text) in english]
    kept: list[Word] = []
    for phrase in _phrases(words, native, english):
        invented = (
            _is_doubtful(phrase, english)
            and not _is_in_company(phrase, surely_english)
            and not _is_heard_again(phrase, listen_alone)
        )
        if not invented:
            kept += phrase
    return kept


def _phrases(words: Sequence[Word], native: frozenset[str], english: frozenset[str]) -> Iterator[list[Word]]:
    only_native = native - EVERYDAY_ENGLISH
    phrase: list[Word] = []
    fitted = False
    for word in words:
        text = _plain(word.text)
        fits = text in english or (text not in only_native and word.confidence < UNSURE_NEIGHBOUR)
        if phrase and (
            fits != fitted
            or phrase[-1].text.endswith(SENTENCE_ENDS)
            or word.start - phrase[-1].end >= PHRASE_BREAK
        ):
            yield phrase
            phrase = []
        phrase.append(word)
        fitted = fits
    if phrase:
        yield phrase


def _is_doubtful(phrase: Sequence[Word], english: frozenset[str]) -> bool:
    known = sum(_plain(word.text) in english for word in phrase)
    if known < FEWEST_WORDS or known <= len(phrase) / 2:
        return False
    return math.exp(fmean(math.log(max(word.confidence, LEAST_CONFIDENCE)) for word in phrase)) < UNSURE


def _is_in_company(phrase: Sequence[Word], surely_english: Sequence[Word]) -> bool:
    start, end = phrase[0].start, phrase[-1].end
    before = sum(start - COMPANY_WITHIN <= word.end <= start for word in surely_english)
    after = sum(end <= word.start <= end + COMPANY_WITHIN for word in surely_english)
    return before + after >= ENOUGH_COMPANY


def _is_heard_again(phrase: Sequence[Word], listen_alone: ListenAlone) -> bool:
    before = [_plain(word.text) for word in phrase]
    again = [_plain(word.text) for word in listen_alone(phrase[0].start, phrase[-1].end)]
    same = SequenceMatcher(None, before, again, autojunk=False).get_matching_blocks()
    return sum(block.size for block in same) >= AGREEMENT * len(before)


def _plain(text: str) -> str:
    return re.sub(r"[^\w']", "", text.lower().replace("’", "'"))
