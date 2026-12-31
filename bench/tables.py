from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from pathlib import Path

from common import RESULTS, read_json

DOCUMENT = Path(__file__).parent.parent / "docs" / "BENCHMARKS.md"
SETS = {"mls_test": "audiobooks", "fleurs_test": "modern sentences"}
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


TABLES: dict[str, Callable[[dict], str]] = {
    "speech": speech,
    "noise": noise,
    "ablation": ablation,
    "correction": correction,
    "encoders": encoders,
    "new_speakers": lessons("mls_train"),
    "known_speakers": lessons("mls_test"),
    "speed": speed,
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
