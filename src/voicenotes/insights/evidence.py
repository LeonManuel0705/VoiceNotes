from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from itertools import groupby, pairwise, takewhile
from operator import attrgetter

from ..text.sentences import is_sentence_end, word_set
from .answers import Task
from .corrections import corrected_date, only_objects, settled, with_date
from .dates import LATER, MONTH, dates_in
from .passages import Passage, Place

TOKEN = re.compile(r"\w+")
POINTS_BACK = re.compile(
    r"(?:(?:Und|And|Also) )?(?:[Dd](?:ie|as|en|er|em)|[Ii]t|[Tt]h(?:ey|em|at|ose|is|ese)) [a-zäöü]"
)
PAGE_AT_END = re.compile(r"\d+\.")
STARTS_WITH_MONTH = re.compile(rf"{MONTH}\b", re.IGNORECASE)
BETWEEN_NUMBERS = word_set("und bis and to")
NUMBERED = word_set(
    "seite seiten aufgabe aufgaben nummer kapitel übung übungen zeile page pages exercise exercises question "
    "questions chapter chapters number"
)
SHORTEST_QUOTE = 3
ENOUGH_OF_QUOTE = 0.8
SLACK = 3
STEM = 5
SENTENCES_BEFORE = 2
SENTENCES_AFTER = 2
LONGEST_OBJECTION = 3
DATE_WORDS = word_set(
    "montag dienstag mittwoch donnerstag freitag samstag sonnabend sonntag januar februar märz april mai "
    "juni juli august september oktober november dezember morgen übermorgen heute monday tuesday wednesday "
    "thursday friday saturday sunday january february june july october december tomorrow today tonight"
)


def _counted(names: str, first: int = 0, step: int = 1) -> dict[str, str]:
    return {name: str(first + step * index) for index, name in enumerate(names.split())}


ONES = _counted("ein zwei drei vier fünf sechs sieben acht neun", 1)
TENS = _counted("zwanzig dreißig vierzig fünfzig sechzig siebzig achtzig neunzig", 20, 10)
NUMBERS = {
    **_counted("null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn"),
    **_counted("fünfzehn sechzehn siebzehn achtzehn neunzehn", 15),
    **TENS,
    **{f"{one}und{ten}": TENS[ten][0] + ONES[one] for one in ONES for ten in TENS},
    **_counted("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen"),
    **_counted("fifteen sixteen seventeen eighteen nineteen twenty", 15),
    **{"hundert": "100", "hundred": "100", "tausend": "1000", "thousand": "1000"},
}


TASK_VERBS = word_set(
    "abgeben bearbeiten bringen durchlesen erledigen halten hausaufgabe hausaufgaben lernen lesen machen "
    "mitbringen schreiben vorbereiten bring complete finish homework learn prepare submit write"
)


@dataclass(frozen=True, slots=True)
class Sentence:
    speaker: str | None
    text: str
    place: Place


class Evidence:
    def __init__(self, passages: Iterable[Passage]) -> None:
        spoken = [
            Sentence(passage.speaker, " ".join(passage.tokens[start:end]), passage.places[start])
            for passage in passages
            for start, end in _sentence_ranges(passage.tokens)
        ]
        self._sentences: list[Sentence] = []
        self._words: list[str] = []
        self._sentence_of: list[int] = []
        done = 0
        while done < len(spoken):
            count, corrected = self._correct(spoken[done : done + LONGEST_OBJECTION])
            if corrected is None:
                corrected = len(self._sentences)
                self._sentences.append(replace(spoken[done], text=settled(spoken[done].text)))
            for sentence in spoken[done : done + count]:
                words = _words(sentence.text)
                self._words += words
                self._sentence_of += [corrected] * len(words)
            done += count
        self._known = set(self._words)

    def _correct(self, following: Sequence[Sentence]) -> tuple[int, int | None]:
        speaker = following[0].speaker
        same_speaker = list(takewhile(lambda sentence: sentence.speaker == speaker, following))
        count = 1
        while count < len(same_speaker) and only_objects(same_speaker[count - 1].text):
            count += 1
        target = self._last_dated_statement(speaker)
        if target is None:
            return 1, None
        correction = " ".join(sentence.text for sentence in same_speaker[:count])
        date = corrected_date(correction, self.sentence(target))
        text = with_date(self.sentence(target), date.group()) if date else None
        if text is None:
            return 1, None
        self._sentences[target] = replace(self._sentences[target], text=text)
        return count, target

    def _last_dated_statement(self, speaker: str | None) -> int | None:
        count = len(self._sentences)
        for index in reversed(range(max(0, count - SENTENCES_BEFORE), count)):
            if self._sentences[index].speaker != speaker or self._is_question(index):
                return None
            if dates_in(self.sentence(index)):
                return index
        return None

    def supports_numbers(self, text: str) -> bool:
        return all(word in self._known for word in _words(text) if word.isdigit() and len(word) > 1)

    def indices(self, matches: Callable[[str], bool]) -> list[int]:
        return [index for index, sentence in enumerate(self._sentences) if matches(sentence.text)]

    def sentence(self, index: int) -> str:
        return self._sentences[index].text

    def following(self, index: int) -> list[str]:
        return [sentence.text for sentence in self._sentences[index + 1 : index + SENTENCES_AFTER + 1]]

    def is_dated(self, index: int) -> bool:
        return bool(dates_and_numbers(self.sentence(index)) & DATE_WORDS)

    def place(self, index: int) -> Place:
        return self._sentences[index].place

    def quotation(self, index: int) -> str:
        sentence = self._sentences[index]
        before = self._sentences[index - 1] if index else None
        if before and POINTS_BACK.match(sentence.text) and before.speaker == sentence.speaker:
            return f"{before.text} {sentence.text}"
        return sentence.text

    def is_about_later(self, index: int) -> bool:
        return any(LATER.search(sentence.text) for sentence in self._nearby(index))

    def _nearby(self, index: int) -> list[Sentence]:
        return self._sentences[max(0, index - SENTENCES_BEFORE) : index + SENTENCES_AFTER + 1]

    def context(self, index: int) -> str:
        lines = []
        for speaker, group in groupby(self._nearby(index), key=attrgetter("speaker")):
            text = " ".join(sentence.text for sentence in group)
            lines.append(f"{speaker}: {text}" if speaker else text)
        return "\n".join(lines)

    def best_sentence(self, task: Task) -> int | None:
        details, subject = dates_and_numbers(task.text), _subject(task.text)

        def shared(index: int) -> int:
            return len(_subject(self.sentence(index)) & subject)

        def fit(index: int) -> tuple[int, bool, int]:
            found = dates_and_numbers(self.sentence(index))
            return len(found & details), bool(found & DATE_WORDS), shared(index)

        quoted = [index for index in self._quoted_sentences(task.quote) if not self._is_question(index)]
        if not quoted:
            return None
        best = max(quoted, key=fit)
        if details & DATE_WORDS and not details <= dates_and_numbers(self.sentence(best)):
            for index, sentence in enumerate(self._sentences):
                complete = details <= dates_and_numbers(sentence.text) and not self._is_question(index)
                if complete and shared(index) > shared(best):
                    best = index
        return best

    def _is_question(self, index: int) -> bool:
        return self.sentence(index).endswith("?")

    def _quoted_sentences(self, quote: str) -> range:
        span = self._find(quote)
        if span is None:
            return range(0)
        return range(self._sentence_of[span[0]], self._sentence_of[span[1] - 1] + 1)

    def dated_neighbours(self, index: int) -> list[int]:
        if self.is_dated(index):
            return []
        subject = _subject(self.sentence(index))
        return [
            other
            for other in (index + 1, index + 2, index - 1)
            if 0 <= other < len(self._sentences)
            and self.is_dated(other)
            and _subject(self.sentence(other)) & subject
        ]

    def _find(self, quote: str) -> tuple[int, int] | None:
        wanted = _words(quote)
        if len(wanted) < SHORTEST_QUOTE:
            return None
        longest = SequenceMatcher(None, self._words, wanted, autojunk=False).find_longest_match()
        first = max(0, longest.a - longest.b - SLACK)
        window = self._words[first : longest.a - longest.b + len(wanted) + SLACK]
        blocks = SequenceMatcher(None, window, wanted, autojunk=False).get_matching_blocks()
        found = [block for block in blocks if block.size > 1]
        if not found or sum(block.size for block in blocks) < ENOUGH_OF_QUOTE * len(wanted):
            return None
        return first + found[0].a, first + found[-1].a + found[-1].size


def dates_and_numbers(text: str) -> set[str]:
    return {word for word in _words(text) if word.isdigit() or word in DATE_WORDS}


def _subject(text: str) -> set[str]:
    return {word[:STEM] for word in _words(text) if len(word) >= STEM and word not in DATE_WORDS}


def says_the_same(task: str, said: str) -> bool:
    return dates_and_numbers(task) == dates_and_numbers(said) and _subject(task) <= _subject(said) | _subject(
        " ".join(TASK_VERBS)
    )


def split_sentences(text: str) -> list[str]:
    tokens = text.split()
    return [" ".join(tokens[start:end]) for start, end in _sentence_ranges(tokens)]


def _sentence_ranges(tokens: Sequence[str]) -> Iterator[tuple[int, int]]:
    if tokens:
        ends = [
            index + 1
            for index in range(len(tokens) - 1)
            if is_sentence_end(tokens, index) or _ends_with_page(tokens, index)
        ]
        yield from pairwise([0, *ends, len(tokens)])


def _ends_with_page(tokens: Sequence[str], index: int) -> bool:
    following = tokens[index + 1]
    if not PAGE_AT_END.fullmatch(tokens[index]) or not following[0].isupper():
        return False
    if STARTS_WITH_MONTH.match(following):
        return False
    before = index - 1
    while before > 0 and (tokens[before].strip(",").isdigit() or tokens[before] in BETWEEN_NUMBERS):
        before -= 1
    return before >= 0 and tokens[before].lower() in NUMBERED


def _words(text: str) -> list[str]:
    return [NUMBERS.get(word, word) for word in TOKEN.findall(text.lower())]
