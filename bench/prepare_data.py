from __future__ import annotations

import csv
import io
import tarfile
from collections import defaultdict
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf
from common import DATA, SAMPLE_RATE, Clip, load_clips, save_dataset
from huggingface_hub import hf_hub_download
from scipy.signal import resample_poly

CLIPS_PER_SPEAKER = 40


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


def prepare_mls(name: str, file: str) -> None:
    table = pq.read_table(fetch("facebook/multilingual_librispeech", f"german/{file}-00000-of-00001.parquet"))
    rows = table.drop(["audio"]).to_pylist()
    speakers = defaultdict(list)
    for index, row in enumerate(rows):
        speakers[row["speaker_id"]].append({**row, "row": index})
    clips, samples, offset = [], [], 0
    for speaker, entries in sorted(speakers.items(), key=lambda item: int(item[0])):
        for row in spread_over_chapters(entries, CLIPS_PER_SPEAKER):
            audio = decode(table["audio"][row["row"]].as_py()["bytes"])
            clips.append(
                Clip(
                    str(row["id"]),
                    name,
                    str(speaker),
                    str(row["chapter_id"]),
                    row["transcript"],
                    offset,
                    len(audio),
                )
            )
            samples.append(audio)
            offset += len(audio)
    save_dataset(name, clips, samples)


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
        "mls_test": lambda: prepare_mls("mls_test", "test"),
        "mls_dev": lambda: prepare_mls("mls_dev", "dev"),
        "mls_train": lambda: prepare_mls("mls_train", "9_hours"),
        "fleurs_test": prepare_fleurs,
    }
    for name, job in jobs.items():
        if not (DATA / f"{name}.json").exists():
            job()
        clips = load_clips(name)
        hours = sum(clip.seconds for clip in clips) / 3600
        print(f"{name}: {len(clips)} clips, {len({clip.speaker for clip in clips})} speakers, {hours:.2f} h")


if __name__ == "__main__":
    main()
