from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass

from ..types import Analysis, DetectedSpeaker, Segment
from .database import insert, rows
from .shapes import pack_embedding

PALETTE_SIZE = 8
SAME_SPEAKER_SHARE = 0.5
KEPT_COLUMNS = ("label", "voice_id", "named", "hidden", "encoder", "embedding")


@dataclass(frozen=True, slots=True)
class Match:
    speaker: dict
    share: float

    @property
    def is_same_speaker(self) -> bool:
        return self.share >= SAME_SPEAKER_SHARE


def earlier_speakers(connection: sqlite3.Connection, note_id: int) -> list[dict]:
    speakers = [
        dict(row)
        for row in rows(connection, "SELECT * FROM speakers WHERE note_id = ? ORDER BY position", (note_id,))
    ]
    for speaker in speakers:
        speaker["spans"] = [
            (row["start"], row["end"])
            for row in rows(
                connection, "SELECT start, end FROM segments WHERE speaker_id = ?", (speaker["id"],)
            )
        ]
    return speakers


def replace_speakers(
    connection: sqlite3.Connection,
    note_id: int,
    analysis: Analysis,
    matches: dict[int, Match],
    encoder: str | None,
) -> dict[int, int]:
    connection.execute("DELETE FROM segments WHERE note_id = ?", (note_id,))
    connection.execute("DELETE FROM speakers WHERE note_id = ?", (note_id,))
    voices = {row["id"]: row for row in rows(connection, "SELECT id, name, color FROM voices")}
    colors = choose_colors(analysis.speakers, voices, matches, first=first_color(note_id))
    speaker_ids = {}
    for position, speaker in enumerate(analysis.speakers, start=1):
        match = matches.get(speaker.index)
        before = match.speaker if match and match.is_same_speaker else None
        voice = voices.get(speaker.voice_id)
        named = before is not None and before["named"]
        speaker_ids[speaker.index] = insert(
            connection,
            "speakers",
            note_id=note_id,
            position=position,
            label=before["label"] if named else (voice["name"] if voice else None),
            voice_id=before["voice_id"] if named else (speaker.voice_id if voice else None),
            named=int(named),
            color=colors[speaker.index],
            hidden=before["hidden"] if before else 0,
            encoder=encoder,
            embedding=pack_embedding(speaker.embedding),
        )
    return speaker_ids


def match_speakers(analysis: Analysis, earlier: list[dict]) -> dict[int, Match]:
    spoken: dict[int, list[Segment]] = {speaker.index: [] for speaker in analysis.speakers}
    for segment in analysis.segments:
        if segment.speaker in spoken:
            spoken[segment.speaker].append(segment)
    candidates = []
    for index, segments in spoken.items():
        seconds = sum(segment.end - segment.start for segment in segments)
        for before in earlier:
            shared = sum(shared_seconds(segment.start, segment.end, before["spans"]) for segment in segments)
            if shared > 0:
                candidates.append((shared, index, Match(before, shared / seconds)))
    matched: dict[int, Match] = {}
    taken: set[int] = set()
    for _, index, match in sorted(candidates, key=lambda item: -item[0]):
        if index not in matched and match.speaker["id"] not in taken:
            matched[index] = match
            taken.add(match.speaker["id"])
    return matched


def bring_back_speakers(
    connection: sqlite3.Connection, note_id: int, earlier: list[dict], matches: dict[int, Match]
) -> None:
    found = [match.speaker for match in matches.values() if match.is_same_speaker]
    found_ids = {speaker["id"] for speaker in found}
    somebody_hidden = any(speaker["hidden"] for speaker in found)
    for before in earlier:
        changed_by_hand = before["named"] or (before["hidden"] and not somebody_hidden)
        if before["id"] in found_ids or not changed_by_hand:
            continue
        nobodys = rows(
            connection,
            "SELECT id, start, end FROM segments WHERE note_id = ? AND speaker_id IS NULL",
            (note_id,),
        )
        said = [
            segment["id"]
            for segment in nobodys
            if shared_seconds(segment["start"], segment["end"], before["spans"])
            > SAME_SPEAKER_SHARE * (segment["end"] - segment["start"])
        ]
        if not said:
            continue
        others = rows(
            connection, "SELECT id, position, color, voice_id FROM speakers WHERE note_id = ?", (note_id,)
        )
        speaker_id = next(
            (row["id"] for row in others if row["voice_id"] and row["voice_id"] == before["voice_id"]), None
        ) or insert(
            connection,
            "speakers",
            note_id=note_id,
            position=max((row["position"] for row in others), default=0) + 1,
            color=free_color(before["color"], {row["color"] for row in others}),
            **{column: before[column] for column in KEPT_COLUMNS},
        )
        for segment_id in said:
            connection.execute(
                "UPDATE segments SET speaker_id = ?, recognised_id = ? WHERE id = ?",
                (speaker_id, speaker_id, segment_id),
            )


def shared_seconds(start: float, end: float, spans: Sequence[tuple[float, float]]) -> float:
    return sum(max(0.0, min(end, last) - max(start, first)) for first, last in spans)


def free_color(wanted: int, taken: set[int]) -> int:
    return next((color for color in (wanted, *range(PALETTE_SIZE)) if color not in taken), wanted)


def first_color(note_id: int) -> int:
    return note_id * 3 % PALETTE_SIZE


def choose_colors(
    speakers: Sequence[DetectedSpeaker],
    voices: dict[int, sqlite3.Row],
    previous: dict[int, Match],
    *,
    first: int,
) -> dict[int, int]:
    chosen: dict[int, int] = {}
    for wanted in (
        {
            speaker.index: voices[speaker.voice_id]["color"]
            for speaker in speakers
            if speaker.voice_id in voices
        },
        {index: match.speaker["color"] for index, match in previous.items()},
    ):
        for index, color in wanted.items():
            if index not in chosen and color not in chosen.values():
                chosen[index] = color
    palette = [(first + step) % PALETTE_SIZE for step in range(PALETTE_SIZE)]
    for place, speaker in enumerate(speakers):
        if speaker.index not in chosen:
            free = [color for color in palette if color not in chosen.values()]
            chosen[speaker.index] = free[0] if free else palette[place % PALETTE_SIZE]
    return chosen


def replace_segments(
    connection: sqlite3.Connection, note_id: int, segments: Sequence[Segment], speaker_ids: dict[int, int]
) -> None:
    for position, segment in enumerate(segments):
        speaker_id = speaker_ids.get(segment.speaker) if segment.speaker is not None else None
        insert(
            connection,
            "segments",
            note_id=note_id,
            position=position,
            start=round(segment.start, 3),
            end=round(segment.end, 3),
            speaker_id=speaker_id,
            recognised_id=speaker_id,
            text=segment.text,
            original=segment.text,
            confidence=round(segment.confidence, 3),
            words=json.dumps(
                [[round(word.start, 3), round(word.end, 3), word.text] for word in segment.words],
                ensure_ascii=False,
                separators=(",", ":"),
            ),
        )
