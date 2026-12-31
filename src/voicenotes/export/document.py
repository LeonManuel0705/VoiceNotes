from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .labels import Labels, format_clock, format_duration, format_moment, labels_for, speaker_name

UNPRINTABLE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ufffe\uffff]")
LINE_BREAKS = re.compile("\r\n|[\r\u2028\u2029]")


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
    hidden = {speaker["id"] for speaker in note["speakers"] if speaker["hidden"]}
    silenced = [segment for segment in note["segments"] if segment["speaker_id"] in hidden]
    insights = note["insights"]
    if insights:
        tasks = [task for task in insights["tasks"] if not _was_said_in(task, silenced)]
        insights = {**insights, "tasks": tasks}
    return {
        **note,
        "speakers": [speaker for speaker in note["speakers"] if speaker["id"] not in hidden],
        "segments": [segment for segment in note["segments"] if segment["speaker_id"] not in hidden],
        "insights": insights,
    }


def _was_said_in(task: dict, segments: list[dict]) -> bool:
    if task["segment_id"] is not None:
        return any(task["segment_id"] == segment["id"] for segment in segments)
    return any(segment["start"] <= task["start"] <= segment["end"] for segment in segments)


def build_document(note: dict) -> Document:
    labels = labels_for(note["language"])
    names = {speaker["id"]: single_line(speaker_name(speaker, labels)) for speaker in note["speakers"]}
    insights = note["insights"] or {"summary": "", "key_points": [], "tasks": [], "topics": []}
    passages = []
    speaking = None
    for segment in note["segments"]:
        text = printable(segment["text"])
        if not text:
            continue
        speaker = names.get(segment["speaker_id"]) if len(names) > 1 else None
        passages.append(
            Passage(format_clock(segment["start"]), speaker if speaker != speaking else None, text)
        )
        speaking = speaker
    return Document(
        labels=labels,
        title=single_line(note["title"]) or labels.untitled,
        details=_details(note, labels, names, insights["topics"]),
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
    note: dict, labels: Labels, names: dict[int, str], topics: list[str]
) -> tuple[tuple[str, str], ...]:
    details = [
        (labels.date, format_moment(note["created_at"], labels)),
        (labels.duration, format_duration(note["duration"] or 0, labels)),
    ]
    if names and (len(names) > 1 or note["speakers"][0]["label"]):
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
