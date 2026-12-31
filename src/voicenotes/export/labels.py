from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from ..text.cleanup import base_language


@dataclass(frozen=True, slots=True)
class Labels:
    code: str
    untitled: str
    date: str
    duration: str
    speakers: str
    topics: str
    summary: str
    key_points: str
    tasks: str
    transcript: str
    voice: str
    unknown: str
    page: str
    hours: str
    minutes: str
    seconds: str
    moment: str
    months: tuple[str, ...]


GERMAN = Labels(
    code="de-DE",
    untitled="Notiz",
    date="Datum",
    duration="Dauer",
    speakers="Stimmen",
    topics="Themen",
    summary="Zusammenfassung",
    key_points="Wichtigste Punkte",
    tasks="Aufgaben",
    transcript="Mitschrift",
    voice="Stimme {}",
    unknown="Unbekannt",
    page="Seite {} von {}",
    hours="{} Std.",
    minutes="{} Min.",
    seconds="{} Sek.",
    moment="{day}. {month} {year}, {clock} Uhr",
    months=(
        "Januar",
        "Februar",
        "März",
        "April",
        "Mai",
        "Juni",
        "Juli",
        "August",
        "September",
        "Oktober",
        "November",
        "Dezember",
    ),
)
ENGLISH = Labels(
    code="en-GB",
    untitled="Note",
    date="Date",
    duration="Length",
    speakers="Voices",
    topics="Topics",
    summary="Summary",
    key_points="Key points",
    tasks="Tasks",
    transcript="Transcript",
    voice="Voice {}",
    unknown="Unknown",
    page="Page {} of {}",
    hours="{} h",
    minutes="{} min",
    seconds="{} s",
    moment="{day} {month} {year}, {clock}",
    months=(
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ),
)


def labels_for(language: str | None) -> Labels:
    return GERMAN if base_language(language) == "de" else ENGLISH


def speaker_name(speaker: dict, labels: Labels) -> str:
    return speaker["label"] or labels.voice.format(speaker["position"])


def format_moment(iso: str, labels: Labels) -> str:
    moment = datetime.fromisoformat(iso).astimezone()
    month = labels.months[moment.month - 1]
    return labels.moment.format(day=moment.day, month=month, year=moment.year, clock=f"{moment:%H:%M}")


def format_duration(seconds: float, labels: Labels) -> str:
    whole = round(seconds)
    if whole < 60:
        return labels.seconds.format(whole)
    hours, minutes = divmod(round(whole / 60), 60)
    parts = [labels.hours.format(hours)] if hours else []
    if minutes:
        parts.append(labels.minutes.format(minutes))
    return " ".join(parts)


def format_clock(seconds: float) -> str:
    minutes, rest = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{rest:02}" if hours else f"{minutes}:{rest:02}"
