from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from pathlib import Path

from common import RESULTS, read_json

DOCUMENT = Path(__file__).parent.parent / "docs" / "BENCHMARKS.md"
SETS = {"mls_test": "audiobooks", "fleurs_test": "modern sentences"}
LONG_LESSONS = {"unseen60": ", unseen speakers", "long60": "", "long90": ""}
PROGRAM_PARTS = {"new_live": "live", "new_file": "files", "new_app": "whole program"}
SPEECH_ROWS = ("old_live", "new_live", "old_file", "new_file", "new_file_int8", "new_app", "turbo")

Row = Sequence[object]


def table(head: Row, rows: Sequence[Row], numbers_from: int = 1) -> str:
    marks = [":---" if index < numbers_from else "---:" for index in range(len(head))]
    return "\n".join("| " + " | ".join(map(str, row)) + " |" for row in (head, marks, *rows))


def with_interval(entry: dict | None) -> str:
    return f"{entry['wer']:.1f} ({entry['low']:.1f} to {entry['high']:.1f})" if entry else "not measured"


def split_errors(entry: dict | None) -> str:
    if not entry:
        return "not measured"
    parts = " + ".join(f"{entry[kind]:.1f}" for kind in ("substitutions", "deletions", "insertions"))
    return f"**{entry['wer']:.1f}** = {parts}"


def speech(results: dict) -> str:
    measured = results["speech_recognition"]
    rows = []
    for name in SPEECH_ROWS:
        if name in measured:
            entry = measured[name]["results"]
            rows.append(
                [measured[name]["label"], *(with_interval(entry.get(f"{part} clean")) for part in SETS)]
            )
    return table(["Word error rate in percent", *SETS.values()], rows)


def noise(results: dict) -> str:
    measured = results["speech_recognition"]
    rows = []
    for part, part_label in SETS.items():
        for name in SPEECH_ROWS:
            entries = measured.get(name, {}).get("results", {})
            cells = [entries.get(f"{part} {level}") for level in ("20 dB", "10 dB", "0 dB")]
            if not any(cells):
                continue
            rows.append([part_label, measured[name]["label"], *map(split_errors, cells)])
            if name == "new_app":
                kept = [cell and cell["main_voice_kept"] for cell in cells]
                rows.append([part_label, "the same, main voice kept", *map(split_errors, kept)])
    return table(["Speech", "Wrong + missing + added words in percent", "20 dB", "10 dB", "0 dB"], rows, 2)


def then_and_now(then: object, now: object) -> str:
    return str(now) if then == now else f"{then} → **{now}**"


def invented(results: dict) -> str:
    first, present = results["speech_recognition_first"], results["speech_recognition"]
    levels = ("clean", "20 dB", "10 dB", "0 dB")

    def wrong_and_added(entry: dict) -> str:
        return f"{entry['wer']:.1f} ({entry['insertions']:.1f})"

    rows = []
    for part, part_label in SETS.items():
        for name, label in PROGRAM_PARTS.items():
            pairs = [
                (first[name]["results"][f"{part} {level}"], present[name]["results"][f"{part} {level}"])
                for level in levels
            ]
            readings = {label: pairs}
            if name == "new_app":
                readings["the same, main voice kept"] = [
                    (then["main_voice_kept"], now["main_voice_kept"]) for then, now in pairs
                ]
            for reading, cells in readings.items():
                shown = [then_and_now(*map(wrong_and_added, pair)) for pair in cells]
                rows.append([part_label, reading, *shown])
    return table(["Speech", "Word error rate (added words)", *levels], rows, 2)


def joining(results: dict) -> str:
    rows = []
    for noise_level in ("quiet", "busy"):
        for name, remark in LONG_LESSONS.items():
            pair = [
                results[key].get(f"{name} {noise_level}") for key in ("long_lessons_first", "long_lessons")
            ]
            if not all(pair):
                continue
            columns = (
                [f"{entry['students_let_through_percent']} %" for entry in pair],
                [f"{entry['teacher_transcript']['wer']:.1f}" for entry in pair],
                [entry["diarisation_error"] for entry in pair],
                [f"{entry['people']['found']}/{entry['people']['real']}" for entry in pair],
                [entry["people"]["without_own_voice"] for entry in pair],
                [f"{entry['people']['in_a_wrong_voice_percent']} %" for entry in pair],
            )
            minutes = f"{pair[1]['minutes']:.0f} minutes{remark}"
            rows.append([noise_level, minutes, *(then_and_now(*column) for column in columns)])
    head = [
        "Room",
        "Length",
        "Others let through",
        "Word error rate, teacher only",
        "Diarisation error",
        "People found/real",
        "People without a voice of their own",
        "Students' words in a wrong voice",
    ]
    return table(head, rows, 2)


def ablation(results: dict) -> str:
    measured = results["speech_recognition"]
    rows = []
    for part, label in SETS.items():
        live = measured["old_live"]["results"][f"{part} clean"]
        uncut = measured["old_live_uncut"]["results"][f"{part} clean"]
        rows.append([label, *map(with_interval, (live, live["last_piece_lost_at_stop"], uncut))])
    head = [
        "Version 1 live, word error rate",
        "last piece kept",
        "last piece lost, as in the app",
        "same clip not cut",
    ]
    return table(head, rows)


def correction(results: dict) -> str:
    measured = results["text_correction"]
    names = {
        "correct_full": "basic rules",
        "all_rules": "all rules, as in the application",
    }
    rows = []
    for step, label in names.items():
        for part, speech_label in SETS.items():
            entry = measured["on_reference_transcripts"][f"{part} {step}"]
            rows.append(
                [
                    label,
                    speech_label,
                    entry["words"],
                    entry["digits_only"],
                    entry["wording_changed"],
                    f"{entry['passages_with_changed_wording_percent']} %",
                ]
            )
    return table(
        [
            "Rules",
            "Text",
            "Words",
            "Numbers turned into digits",
            "Other words changed",
            "Passages with a changed word",
        ],
        rows,
        2,
    )


def encoders(results: dict) -> str:
    rows = []
    for key in (key for key in results if key.startswith("voices/")):
        entry = results[key]
        cells = [
            entry["pairs"][f"{condition} {seconds} s"]["eer"]
            for condition in ("clean", "babble", "classroom")
            for seconds in ("1.5", "3", "6")
        ]
        rows.append([entry["label"], *(f"{cell:.1f}" for cell in cells), entry["megabytes"]])
    rows.sort(key=lambda row: float(row[8]))
    lengths = [
        f"{condition} {seconds} s"
        for condition in ("clean", "babble", "room")
        for seconds in ("1.5", "3", "6")
    ]
    return table(["Equal error rate in percent", *lengths, "MB"], rows)


def lessons(cast: str) -> Callable[[dict], str]:
    def build(results: dict) -> str:
        rows = []
        for noise_level in ("quiet", "busy"):
            for name in ("old_unfiltered", "old_filter", "new_known_voice"):
                entry = results.get(f"classroom/{name}", {})
                row = entry.get(noise_level, {}).get("by_cast", {}).get(cast)
                if not row:
                    continue
                rows.append(
                    [
                        noise_level,
                        entry["label"],
                        row["lessons"],
                        f"{row['teacher_kept_percent']} %",
                        f"{row['worst_teacher_kept_percent']} %",
                        f"{row['students_let_through_percent']} %",
                        with_interval(row["teacher_transcript"]),
                        f"{row['repeated_words_percent']} %",
                        row.get("diarisation", {}).get("error", "does not exist"),
                    ]
                )
        head = [
            "Room",
            "System",
            "Lessons",
            "Teacher's words kept",
            "in the worst lesson",
            "Others let through",
            "Word error rate, teacher only",
            "Words in repeated sentences",
            "Diarisation error",
        ]
        return table(head, rows, 2)

    return build


def speed(results: dict) -> str:
    measured = results["speed"]
    labels = {"speech": "Recognition", "speakers": "Speaker separation", "whole": "Everything"}
    columns = {
        "seconds_per_hour": "Seconds for one hour of audio",
        "processor_seconds_per_hour": "Processor seconds for one hour",
        "peak_memory_mb": "Peak memory in MB",
    }
    rows = [[label, *(measured[part][column] for column in columns)] for part, label in labels.items()]
    return table([measured["label"], *columns.values()], rows)


def long_lessons(results: dict) -> str:
    measured = results["long_lessons"]
    rows = []
    for noise_level in ("quiet", "busy"):
        short = results["classroom/new_known_voice"][noise_level]["by_cast"]["mls_train"]
        groups = measured[f"short {noise_level}"]
        found = " ".join(f"{group['found']}/{group['real']}" for group in groups)
        rows.append(
            [
                noise_level,
                f"6 minutes, {short['lessons']} lessons",
                f"{short['teacher_kept_percent']} %",
                f"{short['students_let_through_percent']} %",
                f"{short['teacher_transcript']['wer']:.1f}",
                "",
                short["diarisation"]["error"],
                found,
                max(group["voices_of_teacher"] for group in groups),
            ]
        )
        for name, remark in LONG_LESSONS.items():
            entry = measured.get(f"{name} {noise_level}")
            if entry:
                parts = [part["wer"] for part in entry["over_time"]]
                rows.append(
                    [
                        noise_level,
                        f"{entry['minutes']:.0f} minutes{remark}",
                        f"{entry['teacher_kept_percent']} %",
                        f"{entry['students_let_through_percent']} %",
                        f"{entry['teacher_transcript']['wer']:.1f}",
                        f"{min(parts)} to {max(parts)}",
                        entry["diarisation_error"],
                        f"{entry['people']['found']}/{entry['people']['real']}",
                        entry["people"]["voices_of_teacher"],
                    ]
                )
    head = [
        "Room",
        "Length",
        "Teacher's words kept",
        "Others let through",
        "Word error rate, teacher only",
        "best and worst ten minutes",
        "Diarisation error",
        "People found/real",
        "Voices found for the teacher",
    ]
    return table(head, rows, 2)


def crowd(results: dict) -> str:
    rows = []
    for noise_level in ("quiet", "busy"):
        first, present = results["crowd_first"][noise_level], results[f"crowd/{noise_level}"]
        lengths = sorted({int(key.split()[2]) for key in present})
        for students in sorted({int(key.split()[0]) for key in present}):
            cells = []
            for minutes in lengths:
                field = f"{students} students, {minutes} minutes"
                shares = [entry[field]["in_a_wrong_voice_percent"] for entry in (first, present)]
                cells.append(then_and_now(*(f"{share:.0f} %" for share in shares)))
            rows.append([noise_level, students, *cells])
    return table(["Room", "Students", *(f"{minutes} minutes" for minutes in lengths)], rows)


def long_speed(results: dict) -> str:
    stages = {
        "recognition": "Recognition",
        "voices": "Comparing voices",
        "sorting": "Sorting them",
        "text": "Writing the text",
    }
    rows = []
    for name, entry in results["long_lessons"].items():
        if not name.startswith("short"):
            parts = [entry["stages"][stage] for stage in stages]
            lesson, noise_level = name.split()[:2]
            rows.append(
                [
                    f"{entry['minutes']:.0f} minutes{LONG_LESSONS.get(lesson, '')}, {noise_level}",
                    entry["run"],
                    *(f"{part['seconds']:.1f} ({part['processor_seconds']:.1f})" for part in parts),
                    round(sum(part["seconds"] for part in parts)),
                    entry["peak_mb"],
                ]
            )
    rows.sort(key=lambda row: (row[1] != "normal", float(str(row[0]).split()[0])))
    head = ["Lesson", "Priority", *stages.values(), "Seconds in total", "Peak memory in MB"]
    return table(head, rows, 2)


TABLES: dict[str, Callable[[dict], str]] = {
    "speech": speech,
    "noise": noise,
    "invented": invented,
    "ablation": ablation,
    "correction": correction,
    "encoders": encoders,
    "new_speakers": lessons("mls_train"),
    "known_speakers": lessons("mls_test"),
    "long_lessons": long_lessons,
    "joining": joining,
    "crowd": crowd,
    "speed": speed,
    "long_speed": long_speed,
}


def main() -> None:
    results = read_json(RESULTS)
    text = DOCUMENT.read_text(encoding="utf-8")
    for name, build in TABLES.items():
        pattern = rf"(<!-- table:{name} -->\n).*?(<!-- end -->)"
        if not re.search(pattern, text, re.DOTALL):
            raise SystemExit(f"{DOCUMENT} has no place for the table {name}.")
        try:
            content = build(results)
        except KeyError as missing:
            content = f"Not measured yet, {missing} is not in the results."
        text = re.sub(
            pattern,
            lambda match, content=content: match[1] + content + "\n" + match[2],
            text,
            flags=re.DOTALL,
        )
    DOCUMENT.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
