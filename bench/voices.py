from __future__ import annotations

import argparse
import time
from collections import defaultdict
from collections.abc import Iterator

import numpy as np
from acoustics import at_snr, babble, in_room, room_response, through_common_microphone, ventilation
from common import OUTPUT, SAMPLE_RATE, Clip, load_audio, load_clips, seed_of, store_result
from encoders import ENCODERS, megabytes, unit

SPLITS = {"tuning": "mls_dev", "report": "mls_test"}
DURATIONS = (1.5, 3.0, 6.0)
CONDITIONS = ("clean", "babble", "classroom")
CLIPS_PER_SPEAKER = 20
ENROLMENT_SECONDS = 30.0
ENROLMENT_WINDOW = 3.0
OLD_THRESHOLD = 0.30
OLD_PROFILE_WINDOWS = 5
BINS = 4000
RESAMPLES = 300


def crop_with_speech(audio: np.ndarray, seconds: float, rng: np.random.Generator) -> np.ndarray:
    length = int(seconds * SAMPLE_RATE)
    if len(audio) <= length:
        return audio
    starts = rng.integers(0, len(audio) - length, 8)
    block = SAMPLE_RATE // 10
    energy = np.sqrt(np.mean(audio[: len(audio) // block * block].reshape(-1, block) ** 2, axis=1))
    active = energy > 0.15 * np.quantile(energy, 0.95)
    shares = [active[start // block : (start + length) // block].mean() for start in starts]
    start = starts[int(np.argmax(shares))]
    return audio[start : start + length]


def in_condition(audio: np.ndarray, clip: Clip, condition: str, rng: np.random.Generator) -> np.ndarray:
    if condition == "babble":
        return at_snr(audio, babble(len(audio), rng, clip.dataset, (clip.speaker,)), 10.0)
    if condition == "classroom":
        audio = through_common_microphone(audio, clip.dataset, clip.speaker)
        audio = in_room(audio, room_response(rng.uniform(1.0, 4.0), 0.6, rng))
        return at_snr(audio, ventilation(len(audio), rng), 15.0)
    return audio


def by_speaker(dataset: str) -> dict[str, list[Clip]]:
    groups = defaultdict(list)
    for clip in load_clips(dataset):
        groups[clip.speaker].append(clip)
    return dict(sorted(groups.items()))


def test_clips(dataset: str, seconds: float, condition: str) -> Iterator[tuple[str, np.ndarray]]:
    for speaker, clips in by_speaker(dataset).items():
        for clip in clips[:CLIPS_PER_SPEAKER]:
            rng = np.random.default_rng(seed_of(clip.id, seconds, condition))
            yield (
                speaker,
                in_condition(crop_with_speech(load_audio(clip), seconds, rng), clip, condition, rng),
            )


def enrolment_clips(dataset: str, condition: str) -> Iterator[tuple[str, np.ndarray]]:
    for speaker, clips in by_speaker(dataset).items():
        rng = np.random.default_rng(seed_of(speaker, "enrolment", condition))
        audio = np.concatenate([load_audio(clip) for clip in clips[CLIPS_PER_SPEAKER:]])
        audio = audio[: int(ENROLMENT_SECONDS * SAMPLE_RATE)]
        audio = in_condition(audio, clips[0], condition, rng)
        window = int(ENROLMENT_WINDOW * SAMPLE_RATE)
        for start in range(0, len(audio) - window + 1, window):
            yield speaker, audio[start : start + window]


def prepared(dataset: str, kind: str, condition: str) -> tuple[np.ndarray, np.ndarray]:
    path = OUTPUT / "clips" / f"{dataset}-{kind}-{condition}.npz"
    if not path.exists():
        enrolling = kind == "enrolment"
        made = (
            enrolment_clips(dataset, condition) if enrolling else test_clips(dataset, float(kind), condition)
        )
        speakers, clips = zip(*made, strict=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(path, speakers=np.array(speakers), clips=np.stack(clips).astype(np.float32))
    stored = np.load(path)
    return stored["speakers"], stored["clips"]


def embeddings(
    encoder: str, dataset: str, kind: str, condition: str, embed_with
) -> tuple[np.ndarray, np.ndarray]:
    path = OUTPUT / "voices" / f"{encoder}-{dataset}-{kind}-{condition}.npz"
    if not path.exists():
        speakers, clips = prepared(dataset, kind, condition)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(path, speakers=speakers, vectors=embed_with()(clips))
    stored = np.load(path)
    return stored["speakers"], stored["vectors"]


def histograms(
    similarity: np.ndarray, rows: np.ndarray, columns: np.ndarray, count: int, pairs_once: bool
) -> np.ndarray:
    first, second = (
        np.triu_indices(len(rows), 1) if pairs_once else np.indices(similarity.shape).reshape(2, -1)
    )
    bins = np.clip(((similarity[first, second] + 1) / 2 * BINS).astype(int), 0, BINS - 1)
    cells = np.ravel_multi_index((rows[first], columns[second], bins), (count, count, BINS))
    return np.bincount(cells, minlength=count * count * BINS).reshape(count, count, BINS)


def error_rates(counts: np.ndarray, weights: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    people = len(counts)
    flat = counts.reshape(people * people, BINS).astype(np.float64)
    own = np.eye(people, dtype=bool)
    same = weights @ flat[own.ravel()]
    different = (np.einsum("ri,rj->rij", weights, weights) * ~own).reshape(len(weights), -1) @ flat
    start = np.zeros((len(weights), 1))
    misses = np.hstack([start, np.cumsum(same, axis=1) / same.sum(axis=1, keepdims=True)])
    alarms = 1 - np.hstack([start, np.cumsum(different, axis=1) / different.sum(axis=1, keepdims=True)])
    return misses, alarms


def equal_error(misses: np.ndarray, alarms: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    index = np.argmin(np.abs(misses - alarms), axis=1)
    rows = np.arange(len(misses))
    return (misses[rows, index] + alarms[rows, index]) / 2, index / BINS * 2 - 1


def verification(
    similarity: np.ndarray, rows: np.ndarray, columns: np.ndarray, pairs_once: bool, threshold: float | None
) -> dict:
    names = sorted(set(rows) | set(columns))
    index = {name: position for position, name in enumerate(names)}
    row_ids = np.array([index[name] for name in rows])
    column_ids = np.array([index[name] for name in columns])
    counts = histograms(similarity, row_ids, column_ids, len(names), pairs_once)
    misses, alarms = error_rates(counts, np.ones((1, len(names))))
    (rate,), (best,) = equal_error(misses, alarms)
    draws = np.random.default_rng(7).multinomial(len(names), np.full(len(names), 1 / len(names)), RESAMPLES)
    low, high = np.percentile(equal_error(*error_rates(counts, draws.astype(float)))[0], [2.5, 97.5])
    result = {
        "eer": round(float(100 * rate), 2),
        "low": round(float(100 * low), 2),
        "high": round(float(100 * high), 2),
        "threshold": round(float(best), 3),
    }
    if threshold is not None:
        cut = round((threshold + 1) / 2 * BINS)
        result |= {
            "used_threshold": threshold,
            "missed": round(float(100 * misses[0, cut]), 2),
            "false_alarms": round(float(100 * alarms[0, cut]), 2),
        }
    return result


def profile_scores(
    speakers: np.ndarray, vectors: np.ndarray, clips: np.ndarray, old: bool
) -> tuple[np.ndarray, np.ndarray]:
    names = np.unique(speakers)
    scores = []
    for name in names:
        own = vectors[speakers == name]
        if old:
            recent = own[-OLD_PROFILE_WINDOWS:] @ clips.T
            scores.append(0.7 * recent.max(axis=0) + 0.3 * recent.mean(axis=0))
        else:
            scores.append(unit(own.mean(axis=0)) @ clips.T)
    return names, np.stack(scores)


def measure(encoder: str, gpu: bool) -> dict:
    loaded = []

    def embed_with():
        if not loaded:
            loaded.append(ENCODERS[encoder].load(gpu))
        return loaded[0]

    result: dict = {
        "label": ENCODERS[encoder].label,
        "megabytes": megabytes(ENCODERS[encoder]),
        "pairs": {},
        "profile": {},
    }
    for condition in CONDITIONS:
        for seconds in DURATIONS:
            name = f"{condition} {seconds:g} s"
            pair_threshold = profile_threshold = None
            for split in ("tuning", "report"):
                dataset = SPLITS[split]
                speakers, vectors = embeddings(encoder, dataset, f"{seconds:g}", condition, embed_with)
                pairs = verification(vectors @ vectors.T, speakers, speakers, True, pair_threshold)
                known, saved = embeddings(encoder, dataset, "enrolment", condition, embed_with)
                names, scores = profile_scores(known, saved, vectors, encoder == "ecapa_old")
                profile = verification(scores, names, speakers, False, profile_threshold)
                pair_threshold = pairs["threshold"]
                profile_threshold = OLD_THRESHOLD if encoder == "ecapa_old" else profile["threshold"]
            result["pairs"][name] = pairs
            result["profile"][name] = profile
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("encoders", nargs="*", default=list(ENCODERS))
    parser.add_argument("--gpu", action="store_true")
    arguments = parser.parse_args()
    for encoder in arguments.encoders:
        started = time.perf_counter()
        result = measure(encoder, arguments.gpu)
        store_result(f"voices/{encoder}", result)
        line = "  ".join(f"{name}: {entry['eer']}" for name, entry in result["pairs"].items())
        print(f"{encoder:18} {line}  ({time.perf_counter() - started:.0f} s)", flush=True)


if __name__ == "__main__":
    main()
