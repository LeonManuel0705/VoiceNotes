from __future__ import annotations

import argparse
import re
import time
import zlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
from common import OUTPUT, read_json, remember, store_result
from legacy import LiveWhisper, VoiceFilter, enrolment_chunks, load_whisper, recorder_chunks
from lessons import CASTS, NOISE_LEVELS, Lesson, SpokenWord, lesson_names
from lessons import load as load_lesson
from normalise import words
from scipy.optimize import linear_sum_assignment
from scoring import compare, word_error_rate

Span = tuple[float, float]
FRAMES_PER_SECOND = 100
COLLAR = 0.25
JOIN_GAP = 0.5
REPEATED_FROM = 4


@dataclass(frozen=True, slots=True)
class Outcome:
    spans: list[Span]
    text: str
    turns: list[tuple[float, float, int]]
    recognised: bool
    seconds: float

    def as_json(self) -> dict:
        return {
            "spans": self.spans,
            "text": self.text,
            "turns": self.turns,
            "recognised": self.recognised,
            "seconds": round(self.seconds, 2),
        }


Runner = Callable[[Lesson], Outcome]


def inside(moment: float, spans: Sequence[Span]) -> bool:
    return any(start <= moment <= end for start, end in spans)


def speech_regions(spoken: Sequence[SpokenWord]) -> dict[str, list[Span]]:
    regions: dict[str, list[list[float]]] = {}
    for word in spoken:
        own = regions.setdefault(word.speaker, [])
        if own and word.start - own[-1][1] <= JOIN_GAP:
            own[-1][1] = max(own[-1][1], word.end)
        else:
            own.append([word.start, word.end])
    return {speaker: [(start, end) for start, end in own] for speaker, own in regions.items()}


def activity(tracks: Sequence[Sequence[Span]], frames: int) -> np.ndarray:
    grid = np.zeros((len(tracks), frames), dtype=bool)
    for row, spans in enumerate(tracks):
        for start, end in spans:
            grid[row, round(start * FRAMES_PER_SECOND) : round(end * FRAMES_PER_SECOND)] = True
    return grid


def diarisation_error(lesson: Lesson, turns: Sequence[tuple[float, float, int]], collar: float) -> dict:
    frames = int(lesson.seconds * FRAMES_PER_SECOND) + 1
    regions = speech_regions(lesson.words)
    truth = activity(list(regions.values()), frames)
    speakers = sorted({speaker for _, _, speaker in turns})
    found = activity(
        [[(start, end) for start, end, own in turns if own == name] for name in speakers], frames
    )
    scored = np.ones(frames, dtype=bool)
    if collar:
        for start, end in (span for spans in regions.values() for span in spans):
            for edge in (start, end):
                low, high = edge - collar, edge + collar
                scored[max(0, round(low * FRAMES_PER_SECOND)) : round(high * FRAMES_PER_SECOND)] = False
    truth, found = truth[:, scored], found[:, scored]
    rows, columns = linear_sum_assignment(-(truth.astype(int) @ found.T.astype(int)))
    correct = (truth[rows] & found[columns]).sum()
    spoken, claimed = truth.sum(axis=0), found.sum(axis=0)
    total = truth.sum()
    return {
        "missed": float(np.maximum(spoken - claimed, 0).sum() / total),
        "false_alarm": float(np.maximum(claimed - spoken, 0).sum() / total),
        "confused": float((np.minimum(spoken, claimed).sum() - correct) / total),
        "found_speakers": len(speakers),
        "true_speakers": len(regions),
    }


@cache
def whisper_small() -> LiveWhisper:
    return LiveWhisper(load_whisper("small", GPU))


@cache
def old_encoder():
    from encoders import ENCODERS

    return ENCODERS["ecapa_old"].load(False)


def old_transcript(pieces: Sequence[np.ndarray]) -> str:
    live = whisper_small()
    live.reset()
    return " ".join(filter(None, map(live.hear, pieces)))


def old_filter(lesson: Lesson) -> Outcome:
    started = time.perf_counter()
    embed = old_encoder()
    chunks = list(recorder_chunks(lesson.audio))
    voice_filter = VoiceFilter.enrol(embed(enrolment_chunks(lesson.enrolment)))
    accepted = voice_filter.accepts(embed([chunk.audio for chunk in chunks]))
    kept = [chunk for chunk, good in zip(chunks, accepted, strict=True) if good]
    text = old_transcript([chunk.audio for chunk in kept])
    return Outcome(
        [(chunk.start, chunk.end) for chunk in kept], text, [], True, time.perf_counter() - started
    )


def old_unfiltered(lesson: Lesson) -> Outcome:
    started = time.perf_counter()
    chunks = list(recorder_chunks(lesson.audio))
    text = old_transcript([chunk.audio for chunk in chunks])
    return Outcome(
        [(chunk.start, chunk.end) for chunk in chunks], text, [], True, time.perf_counter() - started
    )


class HeardOnce:
    def __init__(self, engine) -> None:
        self._engine = engine
        self._heard: dict[int, object] = {}
        self.name, self.label = engine.name, engine.label

    def transcribe(self, audio: np.ndarray, language: str | None = None, progress=None):
        key = zlib.crc32(audio.tobytes())
        if key not in self._heard:
            self._heard[key] = self._engine.transcribe(audio, language, progress)
        return self._heard[key]


class EmbeddedOnce:
    def __init__(self, encoder) -> None:
        self._encoder = encoder
        self._vectors: dict[int, np.ndarray] = {}
        self.dimension = encoder.dimension

    def embed(self, clips: Sequence[np.ndarray]) -> np.ndarray:
        keys = [zlib.crc32(clip.tobytes()) for clip in clips]
        missing = {key: clip for key, clip in zip(keys, clips, strict=True) if key not in self._vectors}
        self._vectors.update(zip(missing, self._encoder.embed(list(missing.values())), strict=True))
        return np.stack([self._vectors[key] for key in keys])


@cache
def new_parts():
    from voicenotes.config import Paths
    from voicenotes.models import ModelStore
    from voicenotes.speakers.encoder import create_encoder
    from voicenotes.speech.registry import create_engine

    store = ModelStore(Paths.resolve().models)
    return HeardOnce(create_engine(store)), EmbeddedOnce(create_encoder(store))


def new_analysis(lesson: Lesson, with_profile: bool) -> Outcome:
    from voicenotes.pipeline import analyse
    from voicenotes.types import KnownVoice

    engine, encoder = new_parts()
    voices = ()
    if with_profile:
        introduction = analyse(lesson.enrolment, engine=engine, encoder=encoder, language="de")
        voice = max(introduction.speakers, key=lambda speaker: speaker.seconds)
        voices = (KnownVoice(1, "Teacher", voice.embedding),)
    started = time.perf_counter()
    analysis = analyse(lesson.audio, engine=engine, encoder=encoder, voices=voices, language="de")
    seconds = time.perf_counter() - started
    if with_profile:
        chosen = {speaker.index for speaker in analysis.speakers if speaker.voice_id == 1}
    else:
        chosen = {max(analysis.speakers, key=lambda speaker: speaker.seconds).index}
    own = [segment for segment in analysis.segments if segment.speaker in chosen]
    turns = [
        (entry.start, entry.end, entry.speaker) for entry in analysis.segments if entry.speaker is not None
    ]
    spans = [(segment.start, segment.end) for segment in own]
    return Outcome(spans, " ".join(segment.text for segment in own), turns, bool(chosen), seconds)


RUNNERS: dict[str, tuple[str, Runner]] = {
    "old_unfiltered": ("VoiceNotes 1, filter off", old_unfiltered),
    "old_filter": ("VoiceNotes 1, voice filter on", old_filter),
    "new_known_voice": ("VoiceNotes 2, saved voice", lambda lesson: new_analysis(lesson, True)),
    "new_main_speaker": (
        "VoiceNotes 2, nothing saved, main speaker",
        lambda lesson: new_analysis(lesson, False),
    ),
}
GPU = False


def repeated_words(text: str) -> int:
    seen, repeated = set(), 0
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        spoken = tuple(words(sentence))
        if len(spoken) >= REPEATED_FROM and spoken in seen:
            repeated += len(spoken)
        seen.add(spoken)
    return repeated


def outcome_path(name: str, lesson: str, noise: str) -> Path:
    return OUTPUT / "classroom" / f"{name}-{lesson}-{noise}.json"


def judge(lesson: Lesson, outcome: dict) -> dict:
    teacher = [word for word in lesson.words if word.speaker == lesson.teacher]
    students = [word for word in lesson.words if word.speaker != lesson.teacher]
    edits = compare(words(" ".join(word.text for word in teacher)), words(outcome["text"]))
    shared = [
        (start, end) for start, end in outcome["spans"] if any(start <= w.middle <= end for w in teacher)
    ]
    result = {
        "teacher_words": len(teacher),
        "teacher_kept": sum(inside(word.middle, outcome["spans"]) for word in teacher),
        "student_words": len(students),
        "students_let_through": sum(inside(word.middle, outcome["spans"]) for word in students),
        "students_beside_teacher": sum(inside(word.middle, shared) for word in students),
        "edits": edits,
        "written_words": len(words(outcome["text"])),
        "repeated_words": repeated_words(outcome["text"]),
        "recognised": outcome["recognised"],
        "speed": lesson.seconds / outcome["seconds"],
    }
    if outcome["turns"]:
        result["diarisation"] = diarisation_error(lesson, outcome["turns"], COLLAR)
        result["diarisation_strict"] = diarisation_error(lesson, outcome["turns"], 0.0)
    return result


def summary(judged: Sequence[dict]) -> dict:
    def total(name: str) -> int:
        return sum(entry[name] for entry in judged)

    result = {
        "teacher_kept_percent": round(100 * total("teacher_kept") / total("teacher_words"), 1),
        "students_let_through_percent": round(
            100 * total("students_let_through") / total("student_words"), 1
        ),
        "of_these_beside_teacher_percent": round(
            100 * total("students_beside_teacher") / max(total("students_let_through"), 1), 1
        ),
        "worst_teacher_kept_percent": round(
            min(100 * e["teacher_kept"] / e["teacher_words"] for e in judged), 1
        ),
        "teacher_transcript": word_error_rate(
            [entry["edits"] for entry in judged], [str(i) for i in range(len(judged))]
        ),
        "repeated_words_percent": round(100 * total("repeated_words") / total("written_words"), 1),
        "lessons": len(judged),
        "teacher_recognised_in": sum(entry["recognised"] for entry in judged),
    }
    for name in ("diarisation", "diarisation_strict"):
        if name in judged[0]:
            parts = {
                key: round(100 * float(np.mean([entry[name][key] for entry in judged])), 1)
                for key in ("missed", "false_alarm", "confused")
            }
            result[name] = {"error": round(sum(parts.values()), 1), **parts}
    if "diarisation" in judged[0]:
        result["speakers_found_and_true"] = [
            [entry["diarisation"]["found_speakers"], entry["diarisation"]["true_speakers"]]
            for entry in judged
        ]
    return result


def report() -> None:
    done = {
        (name, lesson, noise): path
        for name in RUNNERS
        for lesson in lesson_names()
        for noise in NOISE_LEVELS
        if (path := outcome_path(name, lesson, noise)).exists()
    }
    measured = [name for name in RUNNERS if any(key[0] == name for key in done)]
    result: dict = {name: {"label": RUNNERS[name][0]} for name in measured}
    for noise in NOISE_LEVELS:
        shared = [
            lesson for lesson in lesson_names() if all((name, lesson, noise) in done for name in measured)
        ]
        for name in measured if shared else ():
            judged = {
                lesson: judge(load_lesson(lesson, noise), read_json(done[name, lesson, noise]))
                for lesson in shared
            }
            row = summary(list(judged.values()))
            halves = {
                dataset: [entry for lesson, entry in judged.items() if lesson.startswith(group)]
                for group, dataset in CASTS.items()
            }
            row["by_cast"] = {dataset: summary(half) for dataset, half in halves.items() if half}
            result[name][noise] = row
            print(
                f"{name:17} {noise:5} {len(shared)} lessons, kept {row['teacher_kept_percent']} %, "
                f"others {row['students_let_through_percent']} %, WER {row['teacher_transcript']['wer']}, "
                f"DER {row.get('diarisation', {}).get('error', '-')}"
            )
    for name in measured:
        store_result(f"classroom/{name}", result[name])


def main() -> None:
    global GPU
    parser = argparse.ArgumentParser()
    parser.add_argument("runners", nargs="*", default=[])
    parser.add_argument("--lessons", nargs="*", default=lesson_names())
    parser.add_argument("--rooms", nargs="*", default=list(NOISE_LEVELS))
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--report", action="store_true")
    arguments = parser.parse_args()
    GPU = arguments.gpu
    for name in arguments.runners:
        for noise in arguments.rooms:
            for lesson_name in arguments.lessons:
                lesson = load_lesson(lesson_name, noise)
                run = RUNNERS[name][1]
                remember(
                    outcome_path(name, lesson_name, noise),
                    lambda run=run, lesson=lesson: run(lesson).as_json(),
                )
                print(name, lesson.id, flush=True)
    if arguments.report:
        report()


if __name__ == "__main__":
    main()
