from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from classroom import judge, new_parts, outcome_path
from common import OUTPUT, read_json, store_result, write_json
from lessons import CASTS, LONG_LESSONS, NOISE_LEVELS, Lesson, lesson_names
from lessons import load as load_lesson
from normalise import words
from scoring import alignment, word_error_rate

WINDOW_SECONDS = 600.0
USUAL_LABEL = "background"
READINGS = ("main_speaker", "saved_voice")
NEW_SPEAKERS = [name for name in lesson_names() if CASTS[name[0]] == "mls_train"]

Turn = tuple[float, float, int]


class Stopwatch:
    def __init__(self) -> None:
        self.stages: dict[str, dict[str, float]] = {}
        self._last = time.perf_counter(), time.process_time()

    def lap(self, stage: str) -> None:
        now = time.perf_counter(), time.process_time()
        entry = self.stages.setdefault(stage, {"seconds": 0.0, "processor_seconds": 0.0})
        entry["seconds"] += now[0] - self._last[0]
        entry["processor_seconds"] += now[1] - self._last[1]
        self._last = now

    def progress(self, stage: str, value: float) -> None:
        if value < 1.0:
            return
        if stage == "speakers":
            stage = "sorting" if "voices" in self.stages else "voices"
        self.lap({"listen": "recognition", "write": "text"}.get(stage, stage))


def path_of(name: str, noise: str, label: str) -> Path:
    remark = "" if label == USUAL_LABEL else f"-{label}"
    return OUTPUT / "long" / f"{name}-{noise}{remark}.json"


def measure(name: str, noise: str, label: str) -> None:
    from voicenotes.pipeline import analyse
    from voicenotes.types import KnownVoice

    lesson = load_lesson(name, noise)
    engine, encoder = new_parts()
    introduction = analyse(lesson.enrolment, engine=engine, encoder=encoder)
    teacher = max(introduction.speakers, key=lambda speaker: speaker.seconds)
    saved = (KnownVoice(1, "Teacher", teacher.embedding),)

    watch = Stopwatch()
    first = analyse(lesson.audio, engine=engine, encoder=encoder, progress=watch.progress)
    second = analyse(lesson.audio, engine=engine, encoder=encoder, voices=saved)
    result: dict = {"minutes": lesson.seconds / 60, "stages": watch.stages}
    for reading, analysis in zip(READINGS, (first, second), strict=True):
        if reading == "saved_voice":
            chosen = {speaker.index for speaker in analysis.speakers if speaker.voice_id == 1}
        else:
            chosen = {max(analysis.speakers, key=lambda speaker: speaker.seconds).index}
        own = [segment for segment in analysis.segments if segment.speaker in chosen]
        result[reading] = {
            "spans": [(segment.start, segment.end) for segment in own],
            "text": " ".join(segment.text for segment in own),
            "turns": [
                (segment.start, segment.end, segment.speaker)
                for segment in analysis.segments
                if segment.speaker is not None
            ],
            "recognised": bool(chosen),
            "seconds": sum(stage["seconds"] for stage in watch.stages.values()),
        }
    write_json(path_of(name, noise, label), result)


def in_own_process(name: str, noise: str, label: str) -> None:
    command = [sys.executable, __file__, name, "--rooms", noise, "--label", label, "--single"]
    if sys.platform == "darwin":
        command = ["/usr/bin/time", "-l", *command]
    finished = subprocess.run(command, capture_output=True, text=True)
    if finished.returncode:
        raise SystemExit(finished.stderr)
    footprint = re.search(r"(\d+)\s+peak memory footprint", finished.stderr)
    memory = round(int(footprint[1]) / 1e6) if footprint else None
    path = path_of(name, noise, label)
    write_json(path, {**read_json(path), "peak_mb": memory, "run": label})


def people(lesson: Lesson, turns: Sequence[Turn]) -> dict:
    ordered = sorted(turns)
    starts = np.array([turn[0] for turn in ordered])
    said_by: dict[int, Counter[str]] = defaultdict(Counter)
    for word in lesson.words:
        for index in range(int(np.searchsorted(starts, word.middle, side="right")) - 1, -1, -1):
            start, end, speaker = ordered[index]
            if end >= word.middle:
                said_by[speaker][word.speaker] += 1
                break
            if word.middle - start > WINDOW_SECONDS:
                break
    owner = {speaker: counts.most_common(1)[0][0] for speaker, counts in said_by.items()}
    voices = Counter(owner.values())
    everybody = {word.speaker for word in lesson.words}
    largest: dict[str, int] = {}
    for speaker, name in owner.items():
        largest[name] = max(largest.get(name, 0), said_by[speaker][name])
    assigned = sum(
        count for counts in said_by.values() for name, count in counts.items() if name != lesson.teacher
    )
    others = sum(word.speaker != lesson.teacher for word in lesson.words)
    own_voice = sum(count for name, count in largest.items() if name != lesson.teacher)
    any_own_voice = sum(said_by[speaker][name] for speaker, name in owner.items() if name != lesson.teacher)
    teacher = sorted(
        (counts[lesson.teacher] for speaker, counts in said_by.items() if owner[speaker] == lesson.teacher),
        reverse=True,
    )
    return {
        "real": len(everybody),
        "found": len({speaker for _, _, speaker in turns}),
        "without_own_voice": len(everybody - set(voices)),
        "split": sum(count > 1 for count in voices.values()),
        "words_of_others": others,
        "in_no_voice_percent": round(100 * (others - assigned) / others, 1),
        "in_a_wrong_voice_percent": round(100 * (assigned - any_own_voice) / max(assigned, 1), 1),
        "in_their_largest_voice_percent": round(100 * own_voice / others, 1),
        "in_a_second_voice_of_theirs_percent": round(100 * (any_own_voice - own_voice) / others, 1),
        "voices_of_teacher": len(teacher),
        "teacher_words_by_voice": teacher,
    }


def over_time(lesson: Lesson, outcome: dict) -> list[dict]:
    spoken = [
        (part, word.middle)
        for word in lesson.words
        if word.speaker == lesson.teacher
        for part in words(word.text)
    ]
    heard = words(outcome["text"])
    total: Counter[int] = Counter(int(moment // WINDOW_SECONDS) for _, moment in spoken)
    wrong: Counter[int] = Counter()
    window = 0
    for left, right in alignment([part for part, _ in spoken], heard):
        if left is not None:
            window = int(spoken[left][1] // WINDOW_SECONDS)
        wrong[window] += left is None or right is None or spoken[left][0] != heard[right]
    return [
        {"from_minute": round(index * WINDOW_SECONDS / 60), "wer": round(100 * wrong[index] / count, 1)}
        for index, count in sorted(total.items())
        if count >= 50
    ]


def summary(lesson: Lesson, outcome: dict) -> dict:
    judged = judge(lesson, outcome)
    error = judged["diarisation"]
    return {
        "teacher_kept_percent": round(100 * judged["teacher_kept"] / judged["teacher_words"], 1),
        "students_let_through_percent": round(
            100 * judged["students_let_through"] / judged["student_words"], 1
        ),
        "teacher_transcript": word_error_rate([judged["edits"]], ["lesson"]),
        "diarisation_error": round(100 * (error["missed"] + error["false_alarm"] + error["confused"]), 1),
        "confused": round(100 * error["confused"], 1),
        "people": people(lesson, outcome["turns"]),
        "over_time": over_time(lesson, outcome),
    }


def report() -> None:
    result: dict = {}
    for noise in NOISE_LEVELS:
        for name in (*LONG_LESSONS, *NEW_SPEAKERS):
            for path in sorted((OUTPUT / "long").glob(f"{name}-{noise}*.json")):
                measured, lesson = read_json(path), load_lesson(name, noise)
                entry = {key: measured[key] for key in ("minutes", "stages", "peak_mb", "run")}
                entry |= summary(lesson, measured["saved_voice"])
                entry["same_text_without_saved_voice"] = (
                    measured["main_speaker"]["text"] == measured["saved_voice"]["text"]
                )
                key = path.stem.replace("-", " ")
                result[key] = entry
                print(key, entry, "\n")
        short = [
            (load_lesson(name, noise), read_json(path))
            for name in NEW_SPEAKERS
            if (path := outcome_path("new_known_voice", name, noise)).exists()
        ]
        result[f"short {noise}"] = [people(lesson, outcome["turns"]) for lesson, outcome in short]
    store_result("long_lessons", result)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*", default=[])
    parser.add_argument("--rooms", nargs="*", default=list(NOISE_LEVELS))
    parser.add_argument("--label", default=USUAL_LABEL)
    parser.add_argument("--single", action="store_true")
    parser.add_argument("--report", action="store_true")
    arguments = parser.parse_args()
    for name in arguments.names:
        for noise in arguments.rooms:
            if arguments.single:
                measure(name, noise, arguments.label)
            elif not path_of(name, noise, arguments.label).exists():
                in_own_process(name, noise, arguments.label)
                print(name, noise, "done", flush=True)
    if arguments.report:
        report()


if __name__ == "__main__":
    main()
