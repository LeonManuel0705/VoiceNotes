from __future__ import annotations

import re
from collections import defaultdict, deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cached_property

from ..types import Word
from .cleanup import EDGES, is_address
from .sentences import word_set
from .timing import spread

HYPHENS = r"\-‐‑"
JOINT = rf"(?:\s+|[{HYPHENS}])"
WORD_OR_MARK = re.compile(r"(?<!\w)(?:\w+|[^\w\s])")
DOTLESS = str.maketrans("İı", "ii")
ENDINGS = ("es", "en", "s", "e", "n")
CAPITAL = r"(?=(?-i:[A-ZÄÖÜ]))"
SIBILANTS = "sxzß"
SHORTEST_STEM_WITH_S = 4
SHORTEST_STEM_WITH_PLURAL = 6
WORDS_ENDING_IN_S = word_set(
    "abends anfangs bereits besonders bestens damals eigens falls jedenfalls keinesfalls links mittags "
    "morgens nachmittags nachts namens notfalls rechts sonntags stets teils übrigens vormittags zusehends"
)
NOT_ANOTHER_WORD = rf"(?!(?:{'|'.join(sorted(WORDS_ENDING_IN_S))})\b)"


@dataclass(frozen=True, slots=True)
class Replacement:
    start: int
    end: int
    written: str


class Entry:
    def __init__(self, source: str, written: str, *, is_heard: bool) -> None:
        self.source = source
        self.written = written
        self.is_heard = is_heard

    @cached_property
    def pattern(self) -> re.Pattern[str]:
        pattern = (
            _heard_pattern(self.source, self.written) if self.is_heard else _written_pattern(self.source)
        )
        return re.compile(pattern, re.IGNORECASE)


class Vocabulary:
    def __init__(self, entries: Iterable[tuple[str, str]] = ()) -> None:
        cleaned = ((" ".join(heard.split()), " ".join(written.split())) for heard, written in entries)
        written_by_heard = {heard.lower(): written for heard, written in cleaned if heard and written}
        ranked = [Entry(heard, written, is_heard=True) for heard, written in written_by_heard.items()]
        ranked += [Entry(text, text, is_heard=False) for text in dict.fromkeys(written_by_heard.values())]
        ranked.sort(key=lambda entry: (len(entry.source), entry.is_heard), reverse=True)
        self._by_first_word: defaultdict[str, list[tuple[int, Entry]]] = defaultdict(list)
        for rank, entry in enumerate(ranked):
            self._by_first_word[_first_word(entry)].append((rank, entry))

    def __bool__(self) -> bool:
        return bool(self._by_first_word)

    def apply(self, text: str) -> str:
        return _replace(text, self._find(text))

    def apply_to_words(self, words: Sequence[Word]) -> list[Word]:
        text = " ".join(word.text for word in words)
        waiting = deque(self._find(text))
        result: list[Word] = []
        group: list[Word] = []
        inside: list[Replacement] = []
        group_start = position = 0
        for word in words:
            if not group:
                group_start = position
            group.append(word)
            position += len(word.text) + 1
            while waiting and waiting[0].start < position:
                inside.append(waiting.popleft())
            if inside and inside[-1].end >= position:
                continue
            source = text[group_start : position - 1]
            shifted = [
                Replacement(item.start - group_start, item.end - group_start, item.written) for item in inside
            ]
            result.extend(spread(_replace(source, shifted).split(), group) if inside else group)
            group, inside = [], []
        return result

    def _find(self, text: str) -> list[Replacement]:
        found: list[Replacement] = []
        done = 0
        for start in WORD_OR_MARK.finditer(text) if self else ():
            if start.start() < done:
                continue
            for entry in self._candidates(start.group()):
                if match := entry.pattern.match(text, start.start()):
                    done = match.end()
                    if entry.is_heard and not _is_part_of_address(text, match.start(), done):
                        found.append(Replacement(match.start(), done, entry.written))
                    break
        return found

    def _candidates(self, word: str) -> list[Entry]:
        folded = _folded(word)
        stems = {folded, *(folded.removesuffix(ending) for ending in ENDINGS)}
        ranked = [item for stem in stems if stem in self._by_first_word for item in self._by_first_word[stem]]
        return [entry for _, entry in sorted(ranked, key=lambda item: item[0])]


def _folded(word: str) -> str:
    return word.translate(DOTLESS).casefold()


def _first_word(entry: Entry) -> str:
    parts = _parts(entry.source) if entry.is_heard else []
    return _folded(WORD_OR_MARK.findall(parts[0] if parts else entry.source)[0])


def _parts(heard: str) -> list[str]:
    return [part for part in re.split(rf"[\s{HYPHENS}]+", heard) if part]


def _replace(text: str, replacements: Iterable[Replacement]) -> str:
    parts: list[str] = []
    done = 0
    for item in replacements:
        parts += [text[done : item.start], item.written]
        done = item.end
    return "".join([*parts, text[done:]])


def _heard_pattern(heard: str, written: str) -> str:
    parts = _parts(heard)
    if not parts:
        return rf"{re.escape(heard)}(?!\w)"
    *leading, last = parts
    lead = "".join(re.escape(part) + JOINT for part in leading)
    endings = _safe_endings(last, written)
    last = re.escape(last)
    if not endings:
        return rf"{lead}{last}(?!\w)"
    inflected = rf"{CAPITAL}{NOT_ANOTHER_WORD}{last}(?=(?:{'|'.join(endings)})(?!\w))"
    return rf"{lead}(?:{last}(?!\w)|{inflected})"


def _written_pattern(written: str) -> str:
    return rf"(?-i:{re.escape(written)})(?=(?:es|en|s|e|n)?(?!\w))"


def _safe_endings(heard: str, written: str) -> tuple[str, ...]:
    if not heard.isalpha() or not written[-1].isalpha():
        return ()
    endings: tuple[str, ...] = ()
    if (
        len(heard) >= SHORTEST_STEM_WITH_S
        and heard[-1] not in SIBILANTS
        and written[-1].lower() not in SIBILANTS
    ):
        endings = ("s",)
    if len(heard) >= SHORTEST_STEM_WITH_PLURAL and heard[-1] == written[-1].lower():
        endings += ("n",) if heard[-1] == "e" else ("e", "es", "en", "n")
    return endings


def _is_part_of_address(text: str, start: int, end: int) -> bool:
    left = max(text.rfind(space, 0, start) for space in " \t\n") + 1
    right = min((at for space in " \t\n" if (at := text.find(space, end)) >= 0), default=len(text))
    token = text[left:right].strip(EDGES)
    return is_address(token) and token != text[start:end]
