from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

RESAMPLES = 2000


@dataclass(frozen=True, slots=True)
class Edits:
    substitutions: int
    deletions: int
    insertions: int
    words: int

    @property
    def errors(self) -> int:
        return self.substitutions + self.deletions + self.insertions


def alignment(reference: Sequence[str], heard: Sequence[str]) -> list[tuple[int | None, int | None]]:
    rows, columns = len(reference), len(heard)
    vocabulary = {word: index for index, word in enumerate(dict.fromkeys([*reference, *heard]))}
    heard_ids = np.array([vocabulary[word] for word in heard], dtype=np.int64)
    steps = np.arange(columns + 1)
    cost = np.empty((rows + 1, columns + 1), dtype=np.int32)
    cost[0] = steps
    for row, word in enumerate(reference, start=1):
        best = cost[row - 1] + 1
        best[1:] = np.minimum(best[1:], cost[row - 1, :-1] + (heard_ids != vocabulary[word]))
        cost[row] = np.minimum.accumulate(best - steps) + steps
    pairs: list[tuple[int | None, int | None]] = []
    row, column = rows, columns
    while row or column:
        if row and column:
            differs = reference[row - 1] != heard[column - 1]
            if cost[row, column] == cost[row - 1, column - 1] + differs:
                row, column = row - 1, column - 1
                pairs.append((row, column))
                continue
        if row and cost[row, column] == cost[row - 1, column] + 1:
            row -= 1
            pairs.append((row, None))
        else:
            column -= 1
            pairs.append((None, column))
    return pairs[::-1]


def compare(reference: Sequence[str], heard: Sequence[str]) -> Edits:
    pairs = alignment(reference, heard)
    return Edits(
        sum(
            1
            for left, right in pairs
            if left is not None and right is not None and reference[left] != heard[right]
        ),
        sum(1 for _, right in pairs if right is None),
        sum(1 for left, _ in pairs if left is None),
        len(reference),
    )


def word_error_rate(edits: Sequence[Edits], groups: Sequence[str]) -> dict:
    names = {name: index for index, name in enumerate(dict.fromkeys(groups))}
    errors, total = np.zeros(len(names)), np.zeros(len(names))
    for edit, group in zip(edits, groups, strict=True):
        errors[names[group]] += edit.errors
        total[names[group]] += edit.words
    rng = np.random.default_rng(11)
    draws = rng.integers(0, len(names), (RESAMPLES, len(names)))
    low, high = np.percentile(errors[draws].sum(axis=1) / total[draws].sum(axis=1), [2.5, 97.5])
    count = total.sum()
    return {
        "wer": round(100 * errors.sum() / count, 2),
        "low": round(100 * low, 2),
        "high": round(100 * high, 2),
        "substitutions": round(100 * sum(edit.substitutions for edit in edits) / count, 2),
        "deletions": round(100 * sum(edit.deletions for edit in edits) / count, 2),
        "insertions": round(100 * sum(edit.insertions for edit in edits) / count, 2),
        "words": int(count),
        "utterances": len(edits),
    }
