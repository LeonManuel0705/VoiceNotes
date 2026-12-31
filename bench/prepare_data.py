from __future__ import annotations

import csv
import io
import tarfile
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf
from common import DATA, SAMPLE_RATE, Clip, load_audio, load_clips, save_dataset
from huggingface_hub import hf_hub_download
from scipy.signal import resample_poly

CLIPS_PER_SPEAKER = 40
LONG_LESSON_FILE = "train-00031-of-00063"
LONG_LESSON_GUESTS = 5
LONG_TEACHER_CLIPS = 280
UNSEEN_LESSON_FILES = ("train-00048-of-00063", "train-00046-of-00063")
UNSEEN_TEACHER_CLIPS = 190


def fetch(repo: str, filename: str) -> Path:
    target = DATA / "raw" / repo / filename
    if target.exists():
        return target
    return Path(hf_hub_download(repo, filename, repo_type="dataset", local_dir=DATA / "raw" / repo))


def decode(data: bytes) -> np.ndarray:
    audio, rate = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    mono = audio.mean(axis=1)
    if rate != SAMPLE_RATE:
        divisor = np.gcd(rate, SAMPLE_RATE)
        mono = resample_poly(mono, SAMPLE_RATE // divisor, rate // divisor)
    return (np.clip(mono, -1, 1) * 32767).astype(np.int16)


def spread_over_chapters(rows: list[dict], count: int) -> list[dict]:
    chapters = defaultdict(list)
    for row in rows:
        chapters[row["chapter_id"]].append(row)
    picked: list[dict] = []
    queues = list(chapters.values())
    while queues and len(picked) < count:
        queues = [queue for queue in queues if queue]
        for queue in queues:
            picked.append(queue.pop(0))
    return picked[:count]


def mls_clips(
    name: str, file: str, count_for: Callable[[dict[str, int]], dict[str, int]]
) -> tuple[list[Clip], list[np.ndarray]]:
    table = pq.read_table(fetch("facebook/multilingual_librispeech", f"german/{file}.parquet"))
    rows = table.drop(["audio"]).to_pylist()
    speakers = defaultdict(list)
    for index, row in enumerate(rows):
        speakers[str(row["speaker_id"])].append({**row, "row": index})
    ordered = dict(sorted(speakers.items(), key=lambda item: int(item[0])))
    counts = count_for({speaker: len(entries) for speaker, entries in ordered.items()})
    clips, samples, offset = [], [], 0
    for speaker, entries in ordered.items():
        for row in spread_over_chapters(entries, counts[speaker]):
            audio = decode(table["audio"][row["row"]].as_py()["bytes"])
            clips.append(
                Clip(
                    str(row["id"]),
                    name,
                    speaker,
                    str(row["chapter_id"]),
                    row["transcript"],
                    offset,
                    len(audio),
                )
            )
            samples.append(audio)
            offset += len(audio)
    return clips, samples


def prepare_mls(name: str, file: str) -> None:
    save_dataset(name, *mls_clips(name, file, lambda speakers: dict.fromkeys(speakers, CLIPS_PER_SPEAKER)))


def prepare_long_lessons() -> None:
    def count_for(speakers: dict[str, int]) -> dict[str, int]:
        teachers = [name for name, clips in speakers.items() if clips >= LONG_TEACHER_CLIPS]
        return dict.fromkeys(speakers, CLIPS_PER_SPEAKER) | dict.fromkeys(teachers[:2], LONG_TEACHER_CLIPS)

    clips, samples = mls_clips("mls_long", LONG_LESSON_FILE, count_for)
    offset = clips[-1].offset + clips[-1].length
    known = {clip.speaker for clip in clips}
    others = [clip for clip in load_clips("mls_train") if clip.speaker not in known]
    full = [
        name for name, count in Counter(clip.speaker for clip in others).items() if count >= CLIPS_PER_SPEAKER
    ]
    for clip in others:
        if clip.speaker in full[:LONG_LESSON_GUESTS]:
            clips.append(replace(clip, dataset="mls_long", offset=offset))
            samples.append(np.round(load_audio(clip) * 32767).astype(np.int16))
            offset += clip.length
    save_dataset("mls_long", clips, samples)


def prepare_unseen_lesson() -> None:
    heard_before = {
        clip.speaker for name in ("mls_test", "mls_dev", "mls_train", "mls_long") for clip in load_clips(name)
    }

    def count_for(speakers: dict[str, int]) -> dict[str, int]:
        new = {name: count for name, count in speakers.items() if name not in heard_before}
        able = [name for name, count in new.items() if count >= UNSEEN_TEACHER_CLIPS]
        return (
            dict.fromkeys(speakers, 0)
            | dict.fromkeys(new, CLIPS_PER_SPEAKER)
            | dict.fromkeys(able[:1], UNSEEN_TEACHER_CLIPS)
        )

    clips: list[Clip] = []
    samples: list[np.ndarray] = []
    offset = 0
    for file in UNSEEN_LESSON_FILES:
        found, audio = mls_clips("mls_unseen", file, count_for)
        clips += [replace(clip, offset=clip.offset + offset) for clip in found]
        samples += audio
        offset += sum(map(len, audio))
    save_dataset("mls_unseen", clips, samples)


def prepare_fleurs() -> None:
    listing = fetch("google/fleurs", "data/de_de/test.tsv").read_text(encoding="utf-8")
    texts = {
        row[1]: (row[0], row[2])
        for row in csv.reader(listing.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE)
    }
    clips, samples, offset = [], [], 0
    with tarfile.open(fetch("google/fleurs", "data/de_de/audio/test.tar.gz")) as archive:
        for member in archive:
            filename = Path(member.name).name
            if not member.isfile() or filename not in texts:
                continue
            sentence, text = texts[filename]
            audio = decode(archive.extractfile(member).read())
            clips.append(
                Clip(filename.removesuffix(".wav"), "fleurs_test", "", sentence, text, offset, len(audio))
            )
            samples.append(audio)
            offset += len(audio)
    save_dataset("fleurs_test", clips, samples)


def main() -> None:
    jobs = {
        "mls_test": lambda: prepare_mls("mls_test", "test-00000-of-00001"),
        "mls_dev": lambda: prepare_mls("mls_dev", "dev-00000-of-00001"),
        "mls_train": lambda: prepare_mls("mls_train", "9_hours-00000-of-00001"),
        "fleurs_test": prepare_fleurs,
        "mls_long": prepare_long_lessons,
        "mls_unseen": prepare_unseen_lesson,
    }
    for name, job in jobs.items():
        if not (DATA / f"{name}.json").exists():
            job()
        clips = load_clips(name)
        hours = sum(clip.seconds for clip in clips) / 3600
        print(f"{name}: {len(clips)} clips, {len({clip.speaker for clip in clips})} speakers, {hours:.2f} h")


if __name__ == "__main__":
    main()
