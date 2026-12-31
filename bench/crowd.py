from __future__ import annotations

import argparse
import zlib
from collections.abc import Sequence
from dataclasses import replace

import numpy as np
from common import OUTPUT, store_result
from lessons import NOISE_LEVELS, Lesson
from lessons import load as load_lesson
from long_lesson import people

LESSON = "long60"
STUDENTS = (3, 5, 8, 12)
MINUTES = (6, 20, 60)
DRAWS = 12


class RememberedVoices:
    def __init__(self, name: str) -> None:
        self._path = OUTPUT / "crowd" / f"{name}.npz"
        self._vectors: dict[int, np.ndarray] = {}
        self._encoder = None
        if self._path.exists():
            stored = np.load(self._path)
            self._vectors = dict(zip(stored["keys"].tolist(), stored["vectors"], strict=True))

    def embed(self, clips: Sequence[np.ndarray]) -> np.ndarray:
        keys = [zlib.crc32(clip.tobytes()) for clip in clips]
        missing = {key: clip for key, clip in zip(keys, clips, strict=True) if key not in self._vectors}
        if missing:
            self._vectors.update(zip(missing, self._compute(list(missing.values())), strict=True))
        return np.stack([self._vectors[key] for key in keys])

    def save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(self._path, keys=list(self._vectors), vectors=np.stack(list(self._vectors.values())))

    def _compute(self, clips: list[np.ndarray]) -> np.ndarray:
        if self._encoder is None:
            from voicenotes.config import Paths
            from voicenotes.models import ModelStore
            from voicenotes.speakers.encoder import create_encoder

            self._encoder = create_encoder(ModelStore(Paths.resolve().models))
        return self._encoder.embed(clips)


def heard_in(lesson: Lesson, regions: Sequence) -> list[frozenset[str]]:
    words = sorted(lesson.words, key=lambda word: word.middle)
    moments = np.array([word.middle for word in words])
    spans = [np.searchsorted(moments, [region.start, region.end]) for region in regions]
    return [frozenset(word.speaker for word in words[first:last]) for first, last in spans]


def one_part(
    lesson: Lesson, regions: Sequence, heard: Sequence[frozenset[str]], students: int, minutes: int, seed: int
) -> tuple[Lesson, list]:
    rng = np.random.default_rng([students, minutes, seed])
    everybody = sorted({word.speaker for word in lesson.words} - {lesson.teacher})
    chosen = {lesson.teacher, *map(str, rng.choice(everybody, students, replace=False))}
    begin = rng.uniform(0, max(lesson.seconds - 60 * minutes, 0))
    end = begin + 60 * minutes
    part = [
        region
        for region, speakers in zip(regions, heard, strict=True)
        if speakers and speakers <= chosen and begin <= region.start and region.end <= end
    ]
    edges = np.array([(region.start, region.end) for region in part])
    inside = tuple(
        word for word in lesson.words if ((edges[:, 0] <= word.middle) & (word.middle <= edges[:, 1])).any()
    )
    return replace(lesson, words=inside), part


def measure(noise: str, encoder: RememberedVoices) -> dict:
    from voicenotes.audio.vad import find_speech
    from voicenotes.speakers.diarise import separate

    lesson = load_lesson(LESSON, noise)
    regions = find_speech(lesson.audio)
    separate(lesson.audio, regions, encoder, ())
    encoder.save()
    heard = heard_in(lesson, regions)
    result = {}
    for students in STUDENTS:
        for minutes in MINUTES:
            found = []
            for seed in range(DRAWS):
                part, chosen = one_part(lesson, regions, heard, students, minutes, seed)
                if len({word.speaker for word in part.words}) < 2:
                    continue
                turns, _ = separate(lesson.audio, chosen, encoder, ())
                found.append(people(part, [(turn.start, turn.end, turn.speaker) for turn in turns]))
            result[f"{students} students, {minutes} minutes"] = {
                key: round(float(np.mean([entry[key] for entry in found])), 1)
                for key in ("real", "found", "without_own_voice", "in_a_wrong_voice_percent")
            }
            print(noise, students, minutes, result[f"{students} students, {minutes} minutes"], flush=True)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rooms", nargs="*", default=list(NOISE_LEVELS))
    for noise in parser.parse_args().rooms:
        store_result(f"crowd/{noise}", measure(noise, RememberedVoices(f"{LESSON}-{noise}")))


if __name__ == "__main__":
    main()
