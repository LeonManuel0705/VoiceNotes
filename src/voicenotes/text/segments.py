from __future__ import annotations

from collections.abc import Iterator, Sequence
from itertools import pairwise
from statistics import fmean

import numpy as np

from ..types import Segment, Turn, Word
from .cleanup import tidy
from .options import DEFAULT_OPTIONS, TextOptions
from .sentences import bare, is_sentence_end, word_set
from .vocabulary import Vocabulary

LONG_PAUSE = 2.0
PAUSE_AFTER_SENTENCE = 1.0
AUDIBLE_GAP = 0.25
COMFORTABLE_LENGTH = 220
SHORT_LENGTH = 80
LONGEST_LENGTH = 450
COMMA_BONUS = 0.3
MOVABLE_WORDS = 2
MOVABLE_SECONDS = 0.5
ENOUGH_COVERAGE = 0.5
REPLIES = word_set(
    "ja nein doch genau okay ok richtig stimmt klar gut danke bitte quatsch hm mhm jawohl "
    "yes no yeah right exactly sure thanks correct wrong"
)

Speakers = list[int | None]


def build_segments(
    words: Sequence[Word],
    turns: Sequence[Turn],
    *,
    language: str | None = None,
    vocabulary: Vocabulary | None = None,
    options: TextOptions = DEFAULT_OPTIONS,
) -> tuple[Segment, ...]:
    spoken = [word for word in words if word.text.strip()]
    if not spoken:
        return ()
    speakers = assign_speakers(spoken, turns)
    segments: list[Segment] = []
    inside_sentence: dict[int | None, bool] = {}
    for speaker, run in _runs(spoken, speakers):
        if vocabulary:
            run = vocabulary.apply_to_words(run)
        run = tidy(run, language, options, begins_sentence=not inside_sentence.get(speaker, False))
        if run:
            inside_sentence[speaker] = not _ends_sentence(run, len(run) - 1)
            segments.extend(_segment(part, speaker) for part in _paragraphs(run))
    return tuple(segments)


def assign_speakers(words: Sequence[Word], turns: Sequence[Turn]) -> Speakers:
    if not turns:
        return [None] * len(words)
    starts = np.array([turn.start for turn in turns])
    ends = np.array([turn.end for turn in turns])
    speakers: Speakers = []
    covered: list[bool] = []
    for word in words:
        overlap = np.minimum(ends, word.end) - np.maximum(starts, word.start)
        best = float(overlap.max())
        candidates = [turns[index].speaker for index in np.flatnonzero(overlap >= best - 1e-6)]
        stays = bool(speakers) and speakers[-1] in candidates
        speakers.append(speakers[-1] if stays else candidates[0])
        covered.append(best >= ENOUGH_COVERAGE * (word.end - word.start))
    _move_changes_to_sentence_ends(words, speakers)
    _absorb_stray_words(words, speakers, covered)
    return speakers


def _move_changes_to_sentence_ends(words: Sequence[Word], speakers: Speakers) -> None:
    for index in range(1, len(words)):
        before, after = speakers[index - 1], speakers[index]
        if before == after or _gap(words, index) >= AUDIBLE_GAP or _ends_sentence(words, index - 1):
            continue
        for count in range(1, MOVABLE_WORDS + 1):
            if _late_change(words, speakers, index, count):
                speakers[index - count : index] = [after] * count
                break
            if _early_change(words, speakers, index, count):
                speakers[index : index + count] = [before] * count
                break


def _late_change(words: Sequence[Word], speakers: Speakers, index: int, count: int) -> bool:
    last = index - count - 1
    return (
        last >= 0
        and speakers[last] == speakers[index - 1]
        and _ends_sentence(words, last)
        and words[index - 1].end - words[last + 1].start <= MOVABLE_SECONDS
    )


def _early_change(words: Sequence[Word], speakers: Speakers, index: int, count: int) -> bool:
    following = index + count
    return (
        following < len(words)
        and all(speaker == speakers[index] for speaker in speakers[index : following + 1])
        and _ends_sentence(words, following - 1)
        and words[following - 1].end - words[index].start <= MOVABLE_SECONDS
        and bare(words[index].text).casefold() not in REPLIES
    )


def _absorb_stray_words(words: Sequence[Word], speakers: Speakers, covered: Sequence[bool]) -> None:
    last = len(words) - 1
    for index in range(len(words)):
        before = speakers[index - 1] if index else None
        after = speakers[index + 1] if index < last else None
        if len(words) == 1 or speakers[index] in (before, after):
            continue
        opens = index == 0 or _ends_sentence(words, index - 1) or _gap(words, index) >= AUDIBLE_GAP
        closes = index == last or _ends_sentence(words, index) or _gap(words, index + 1) >= AUDIBLE_GAP
        if covered[index] and opens and closes:
            continue
        if before is None or after is None:
            speakers[index] = after if before is None else before
        elif opens != closes:
            speakers[index] = after if opens else before
        else:
            speakers[index] = before if _gap(words, index) <= _gap(words, index + 1) else after


def _runs(words: Sequence[Word], speakers: Speakers) -> Iterator[tuple[int | None, list[Word]]]:
    cuts = [
        index
        for index in range(1, len(words))
        if speakers[index] != speakers[index - 1] or _gap(words, index) >= LONG_PAUSE
    ]
    for start, end in pairwise([0, *cuts, len(words)]):
        yield speakers[start], list(words[start:end])


def _paragraphs(words: Sequence[Word]) -> Iterator[list[Word]]:
    waiting = _length(words)
    paragraph: list[Word] = []
    for sentence in _sentences(words):
        length, added = _length(paragraph), _length(sentence)
        pause = sentence[0].start - paragraph[-1].end if paragraph else 0.0
        comfortable = length >= COMFORTABLE_LENGTH or length + added > LONGEST_LENGTH
        paused = pause >= PAUSE_AFTER_SENTENCE and length >= SHORT_LENGTH
        if paragraph and waiting >= SHORT_LENGTH and (comfortable or paused):
            yield paragraph
            paragraph = []
        paragraph.extend(sentence)
        waiting -= added
    if paragraph:
        yield paragraph


def _sentences(words: Sequence[Word]) -> Iterator[list[Word]]:
    ends = [index + 1 for index in range(len(words) - 1) if _ends_sentence(words, index)]
    for start, end in pairwise([0, *ends, len(words)]):
        rest = list(words[start:end])
        while _length(rest) > LONGEST_LENGTH:
            cut = _best_cut(rest)
            yield rest[:cut]
            rest = rest[cut:]
        yield rest


def _best_cut(words: Sequence[Word]) -> int:
    best, best_score = 1, -1.0
    length = 0
    remaining = _length(words)
    for index in range(1, len(words)):
        length += len(words[index - 1].text) + 1
        if length > LONGEST_LENGTH:
            break
        roomy = length >= SHORT_LENGTH and remaining - length >= SHORT_LENGTH
        score = _gap(words, index) + COMMA_BONUS * (words[index - 1].text[-1] in ",;:")
        if roomy and score >= best_score:
            best, best_score = index, score
    return best


def _segment(words: Sequence[Word], speaker: int | None) -> Segment:
    return Segment(
        start=words[0].start,
        end=words[-1].end,
        text=" ".join(word.text for word in words),
        speaker=speaker,
        words=tuple(words),
        confidence=fmean(word.confidence for word in words),
    )


def _ends_sentence(words: Sequence[Word], index: int) -> bool:
    nearby = [word.text.strip() for word in words[max(0, index - 1) : index + 2]]
    return is_sentence_end(nearby, min(index, 1))


def _gap(words: Sequence[Word], index: int) -> float:
    return words[index].start - words[index - 1].end


def _length(words: Sequence[Word]) -> int:
    return sum(len(word.text) + 1 for word in words)
