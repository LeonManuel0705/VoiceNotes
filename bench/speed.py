from __future__ import annotations

import argparse
import json
import platform
import re
import subprocess
import sys
import time
from collections.abc import Callable

import numpy as np
from common import SAMPLE_RATE, store_result
from lessons import lesson_names
from lessons import load as load_lesson

PARTS = ("speech", "speakers", "whole")
WARM_UP_SECONDS = 20


def prepared(part: str) -> tuple[float, Callable[[np.ndarray], object]]:
    from voicenotes.audio.vad import find_speech
    from voicenotes.config import Paths
    from voicenotes.models import ModelStore
    from voicenotes.pipeline import analyse
    from voicenotes.speakers.diarise import separate
    from voicenotes.speakers.encoder import create_encoder
    from voicenotes.speech.registry import create_engine

    store = ModelStore(Paths.resolve().models)
    engine, encoder = create_engine(store), create_encoder(store)
    needed = {"speech": [engine], "speakers": [encoder], "whole": [engine, encoder]}[part]
    started = time.perf_counter()
    for model in needed:
        model.load()
    loading = time.perf_counter() - started
    run = {
        "speech": lambda samples: engine.transcribe(samples, "de"),
        "speakers": lambda samples: separate(samples, find_speech(samples), encoder, ()),
        "whole": lambda samples: analyse(samples, engine=engine, encoder=encoder, language="de"),
    }[part]
    return loading, run


def measure(part: str, lessons: int, repeats: int) -> None:
    audio = np.concatenate([load_lesson(name, "quiet").audio for name in lesson_names()[:lessons]])
    loading, run = prepared(part)
    run(audio[: WARM_UP_SECONDS * SAMPLE_RATE])
    wall, processor = [], []
    for _ in range(repeats):
        started, busy = time.perf_counter(), time.process_time()
        run(audio)
        wall.append(time.perf_counter() - started)
        processor.append(time.process_time() - busy)
    hours = len(audio) / SAMPLE_RATE / 3600
    result = {
        "minutes_of_audio": round(60 * hours, 1),
        "repeats": repeats,
        "seconds_to_load": round(loading, 2),
        "seconds_per_hour": round(float(np.median(wall)) / hours),
        "processor_seconds_per_hour": round(float(np.median(processor)) / hours),
    }
    print(json.dumps(result))


def in_own_process(part: str, lessons: int, repeats: int) -> dict:
    command = [sys.executable, __file__, "--single", part]
    command += ["--lessons", str(lessons), "--repeats", str(repeats)]
    if sys.platform == "darwin":
        command = ["/usr/bin/time", "-l", *command]
    finished = subprocess.run(command, capture_output=True, text=True)
    if finished.returncode:
        raise SystemExit(finished.stderr)
    result = json.loads(finished.stdout.splitlines()[-1])
    footprint = re.search(r"(\d+)\s+peak memory footprint", finished.stderr)
    if footprint:
        result["peak_memory_mb"] = round(int(footprint[1]) / 1e6)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("parts", nargs="*", default=list(PARTS))
    parser.add_argument("--single", choices=PARTS)
    parser.add_argument("--lessons", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--label", default=platform.machine())
    arguments = parser.parse_args()
    if arguments.single:
        measure(arguments.single, arguments.lessons, arguments.repeats)
        return
    result: dict = {"label": arguments.label}
    for part in arguments.parts:
        result[part] = in_own_process(part, arguments.lessons, arguments.repeats)
        print(part, result[part], flush=True)
    store_result("speed", result)


if __name__ == "__main__":
    main()
