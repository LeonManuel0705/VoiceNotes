from __future__ import annotations

import os
from pathlib import Path


def expose_cuda_libraries() -> None:
    folder = os.environ.get("VOICENOTES_BENCH_CUDA")
    if folder and hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(Path(folder)))
        os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"
