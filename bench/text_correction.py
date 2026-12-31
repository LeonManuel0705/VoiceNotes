from __future__ import annotations

import argparse
import re
from collections import Counter
from collections.abc import Callable, Iterable

from common import load_clips, store_result
from legacy_app import all_rules
from legacy_corrector import TextCorrector
from normalise import number, words
from scoring import alignment, compare, word_error_rate
from speech_recognition import DATASETS, selection, transcripts

RECOGNISERS = ("old_live", "old_file", "new_file")
CONTEXT = 4
SENTENCES_PER_NOTE = 12

Pair = tuple[str, str]


def visible_words(text: str) -> list[str]:
    return [
        word
        for token in re.sub(r"(?<=[^\W\d_])\.(?=[^\W\d_])", " ", text.lower()).split()
        if (word := re.sub(r"^[.,!?;:»«„“\"']+|[.,!?;:»«„“\"']+$", "", token))
    ]


def changes(before: str, after: str) -> list[tuple[Pair, str]]:
    left, right = visible_words(before), visible_words(after)
    found = []
    for old, new in alignment(left, right):
        was = left[old] if old is not None else ""
        became = right[new] if new is not None else ""
        if was == became:
            continue
        excerpt = " ".join(left[max(0, old - CONTEXT) : old + CONTEXT + 1]) if old is not None else ""
        found.append(((was, became), excerpt))
    return found


def is_only_a_number(pair: Pair) -> bool:
    return bool(pair[0] and pair[1]) and number(pair[0]) == pair[1]


def damage(texts: Iterable[str], correct: Callable[[str], str]) -> dict:
    total = touched = numbers = 0
    kinds: Counter[Pair] = Counter()
    excerpts: dict[Pair, str] = {}
    sentences = damaged = 0
    for text in texts:
        found = changes(text, correct(text))
        total += len(visible_words(text))
        harmless = sum(is_only_a_number(pair) for pair, _ in found)
        touched += len(found)
        numbers += harmless
        sentences += 1
        damaged += len(found) > harmless
        for pair, excerpt in found:
            if not is_only_a_number(pair):
                kinds[pair] += 1
                excerpts.setdefault(pair, excerpt)
    return {
        "words": total,
        "changed": touched,
        "changed_percent": round(100 * touched / total, 2),
        "digits_only": numbers,
        "wording_changed": touched - numbers,
        "wording_changed_percent": round(100 * (touched - numbers) / total, 2),
        "passages": sentences,
        "passages_with_changed_wording_percent": round(100 * damaged / sentences, 1),
        "most_frequent": [
            {"was": pair[0], "became": pair[1], "count": count, "in": excerpts[pair]}
            for pair, count in kinds.most_common(25)
        ],
    }


def sentence_ends(text: str) -> int:
    return len(re.findall(r"[.!?][\"“”»«)]*(?=\s|$)", text))


def lost_sentence_ends(texts: list[str], correct: Callable[[str], str]) -> dict:
    notes = [
        " ".join(texts[start : start + SENTENCES_PER_NOTE])
        for start in range(0, len(texts), SENTENCES_PER_NOTE)
    ]
    before = sum(map(sentence_ends, notes))
    after = sum(sentence_ends(correct(note)) for note in notes)
    return {"sentence_ends": before, "left": after, "lost_percent": round(100 * (before - after) / before, 1)}


def main() -> None:
    argparse.ArgumentParser().parse_args()
    corrector = TextCorrector("de")
    rules = all_rules()
    steps: dict[str, Callable[[str], str]] = {
        "correct_instant": corrector.correct_instant,
        "correct_full": corrector.correct_full,
        "all_rules": rules,
    }
    result: dict = {"on_reference_transcripts": {}, "sentence_ends": {}, "on_recognition_output": {}}
    for dataset in DATASETS:
        clips = selection(dataset, "clean")
        texts = list(dict.fromkeys(clip.text for clip in load_clips(dataset)))
        for step, correct in steps.items():
            entry = damage(texts, correct)
            result["on_reference_transcripts"][f"{dataset} {step}"] = entry
            print(dataset, step, entry["changed_percent"], entry["wording_changed_percent"])
            if dataset == "fleurs_test":
                result["sentence_ends"][step] = lost_sentence_ends(texts, correct)
        for recogniser in RECOGNISERS:
            heard = transcripts(recogniser, dataset, "clean")
            if any(clip.id not in heard for clip in clips):
                continue
            groups = [clip.speaker or clip.id for clip in clips]
            readings: dict[str, Callable[[dict], str]] = {
                "raw": lambda entry: entry["text"],
                "correct_full": lambda entry: corrector.correct_full(entry["text"]),
                "as_saved": lambda entry: rules.saved([*entry["pieces"], entry["lost_at_stop"]]),
            }
            row = {}
            for name, read in readings.items():
                edits = [compare(words(clip.text), words(read(heard[clip.id]))) for clip in clips]
                row[name] = word_error_rate(edits, groups)
            result["on_recognition_output"][f"{dataset} {recogniser}"] = row
            print(dataset, recogniser, {name: value["wer"] for name, value in row.items()})
    store_result("text_correction", result)


if __name__ == "__main__":
    main()
