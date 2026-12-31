from __future__ import annotations

import argparse
import platform
import resource
import subprocess
import sys
import time

from common import SAMPLE_RATE, THREADS, load_audio, load_clips, store_result
from encoders import ENCODERS

DURATIONS = (1.5, 3.0, 6.0)
REPEATS = 15


def measure(name: str) -> None:
    baseline = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    embed = ENCODERS[name].load(False)
    clip = load_audio(next(clip for clip in load_clips("mls_test") if clip.seconds > max(DURATIONS)))
    times = []
    for seconds in DURATIONS:
        audio = clip[: int(seconds * SAMPLE_RATE)]
        embed([audio])
        runs = []
        for _ in range(REPEATS):
            started = time.perf_counter()
            embed([audio])
            runs.append(time.perf_counter() - started)
        times.append(1000 * min(runs))
    grown = (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - baseline) / (
        1 << 20 if sys.platform == "darwin" else 1 << 10
    )
    print(*(f"{value:.2f}" for value in times), f"{grown:.0f}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("encoders", nargs="*", default=list(ENCODERS))
    parser.add_argument("--single")
    arguments = parser.parse_args()
    if arguments.single:
        measure(arguments.single)
        return
    result = {"machine": platform.machine(), "threads": THREADS, "encoders": {}}
    for name in arguments.encoders:
        output = subprocess.run(
            [sys.executable, __file__, "--single", name], check=True, capture_output=True, text=True
        )
        *times, memory = map(float, output.stdout.split()[-4:])
        labels = [f"{seconds:g} s" for seconds in DURATIONS]
        result["encoders"][name] = {
            "milliseconds": dict(zip(labels, times, strict=True)),
            "memory_mb": memory,
        }
        line = "  ".join(f"{label} {value:.1f} ms" for label, value in zip(labels, times, strict=True))
        print(f"{name:18} {line}  {memory:.0f} MB", flush=True)
    store_result("encoder_speed", result)


if __name__ == "__main__":
    main()
