from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from ..hidden import divide_segments
from .labels import Labels, format_clock, format_duration, format_moment, labels_for, speaker_name

UNPRINTABLE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ufffe\uffff]")
LINE_BREAKS = re.compile("\r\n|[\r\u2028\u2029]")
PAUSE_SECONDS = 3
PARAGRAPH_SECONDS = 60
PARAGRAPH_SEGMENTS = 8


@dataclass(frozen=True, slots=True)
class Passage:
    clock: str
    speaker: str | None
    text: str


@dataclass(frozen=True, slots=True)
class TaskLine:
    clock: str
    text: str


@dataclass(frozen=True, slots=True)
class Document:
    labels: Labels
    title: str
    details: tuple[tuple[str, str], ...]
    summary: str
    key_points: tuple[str, ...]
    tasks: tuple[TaskLine, ...]
    passages: tuple[Passage, ...]

    @property
    def has_insights(self) -> bool:
        return bool(self.summary or self.key_points or self.tasks)


def printable(text: str) -> str:
    normal = unicodedata.normalize("NFC", LINE_BREAKS.sub("\n", text)).replace("\t", " ")
    return UNPRINTABLE.sub("", normal).strip()


def single_line(text: str) -> str:
    return " ".join(printable(text).split())


def visible_note(note: dict, *, include_hidden: bool) -> dict:
    if include_hidden:
        return note
    visible, silenced = divide_segments(note)
    insights = note["insights"]
    if insights:
        tasks = [task for task in insights["tasks"] if not _was_said_in(task, silenced)]
        insights = {**insights, "tasks": tasks}
    return {
        **note,
        "speakers": [speaker for speaker in note["speakers"] if not speaker["hidden"]],
        "segments": visible,
        "insights": insights,
    }


def _was_said_in(task: dict, segments: list[dict]) -> bool:
    if task["segment_id"] is not None:
        return any(task["segment_id"] == segment["id"] for segment in segments)
    return any(segment["start"] <= task["start"] <= segment["end"] for segment in segments)


def paragraphs(segments: list[dict]) -> list[list[dict]]:
    timed = any(segment["end"] > 0 for segment in segments)
    found: list[list[dict]] = []
    for segment in segments:
        if not printable(segment["text"]):
            continue
        if found and _continues(found[-1], segment, timed=timed):
            found[-1].append(segment)
        else:
            found.append([segment])
    return found


def _continues(paragraph: list[dict], segment: dict, *, timed: bool) -> bool:
    last = paragraph[-1]
    if last["speaker_id"] != segment["speaker_id"]:
        return False
    if not timed:
        return len(paragraph) < PARAGRAPH_SEGMENTS
    return (
        segment["start"] - last["end"] < PAUSE_SECONDS
        and last["end"] - paragraph[0]["start"] < PARAGRAPH_SECONDS
    )


def build_document(note: dict) -> Document:
    labels = labels_for(note["language"])
    names = {speaker["id"]: single_line(speaker_name(speaker, labels)) for speaker in note["speakers"]}
    insights = note["insights"] or {"summary": "", "key_points": [], "tasks": [], "topics": []}
    passages = []
    speaking = None
    spoken = paragraphs(note["segments"])
    somebody_unknown = any(paragraph[0]["speaker_id"] not in names for paragraph in spoken)
    several = bool(names) and len(names) + somebody_unknown > 1
    for paragraph in spoken:
        speaker = names.get(paragraph[0]["speaker_id"], labels.unknown) if several else None
        text = " ".join(printable(segment["text"]) for segment in paragraph)
        passages.append(
            Passage(format_clock(paragraph[0]["start"]), speaker if speaker != speaking else None, text)
        )
        speaking = speaker
    return Document(
        labels=labels,
        title=single_line(note["title"]) or labels.untitled,
        details=_details(note, labels, names, insights["topics"], several=several),
        summary=printable(insights["summary"]),
        key_points=_lines(insights["key_points"]),
        tasks=tuple(
            TaskLine(format_clock(task["start"]), text)
            for task in insights["tasks"]
            if (text := single_line(task["text"]))
        ),
        passages=tuple(passages),
    )


def _details(
    note: dict, labels: Labels, names: dict[int, str], topics: list[str], *, several: bool
) -> tuple[tuple[str, str], ...]:
    details = [
        (labels.date, format_moment(note["created_at"], labels)),
        (labels.duration, format_duration(note["duration"] or 0, labels)),
    ]
    if several or (names and note["speakers"][0]["label"]):
        voices = [
            f"{names[speaker['id']]} ({format_duration(speaker['seconds'], labels)})"
            for speaker in note["speakers"]
        ]
        details.append((labels.speakers, ", ".join(voices)))
    if topics:
        details.append((labels.topics, ", ".join(_lines(topics))))
    return tuple(details)


def _lines(items: list[str]) -> tuple[str, ...]:
    return tuple(line for item in items if (line := single_line(item)))
