from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import groupby

from ..export.captions import aligned_words
from ..export.document import single_line, visible_note
from ..export.labels import labels_for, speaker_name

LONGEST_PASSAGE = 1200


@dataclass(frozen=True, slots=True)
class Place:
    segment_id: int
    start: float


@dataclass(frozen=True, slots=True)
class Passage:
    speaker: str | None
    tokens: tuple[str, ...]
    places: tuple[Place, ...]

    @property
    def text(self) -> str:
        return " ".join(self.tokens)


def read_passages(note: dict) -> list[Passage]:
    visible = visible_note(note, include_hidden=False)
    labels = labels_for(note["language"])
    names = {speaker["id"]: single_line(speaker_name(speaker, labels)) for speaker in visible["speakers"]}
    somebody_unknown = any(segment["speaker_id"] not in names for segment in visible["segments"])
    several = bool(names) and len(names) + somebody_unknown > 1
    spoken = [
        _passage(segment, names.get(segment["speaker_id"], labels.unknown) if several else None)
        for segment in visible["segments"]
    ]
    return [
        joined
        for _, group in groupby(filter(None, spoken), key=lambda passage: passage.speaker)
        for joined in _joined(list(group))
    ]


def _passage(segment: dict, speaker: str | None) -> Passage | None:
    tokens = tuple(single_line(segment["text"]).split())
    if not tokens:
        return None
    if segment["words"]:
        starts = [round(word.start, 3) for word in aligned_words(segment)]
    else:
        starts = [segment["start"]] * len(tokens)
    return Passage(speaker, tokens, tuple(Place(segment["id"], start) for start in starts))


def _joined(passages: Sequence[Passage]) -> Iterator[Passage]:
    waiting: list[Passage] = []
    for passage in passages:
        waiting.append(passage)
        if sum(len(item.text) for item in waiting) > LONGEST_PASSAGE:
            yield _merge(waiting)
            waiting = []
    if waiting:
        yield _merge(waiting)


def _merge(passages: Sequence[Passage]) -> Passage:
    return Passage(
        passages[0].speaker,
        tuple(token for passage in passages for token in passage.tokens),
        tuple(place for passage in passages for place in passage.places),
    )
