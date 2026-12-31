from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

LOAD_A_MODEL = """
from pathlib import Path

from voicenotes.audio import vad
from voicenotes.onnx import onnxruntime

model = next(Path(vad.__file__).parent.rglob("*.onnx"))
onnxruntime.InferenceSession(str(model))
"""


def test_loading_a_model_leaves_no_telemetry_behind(tmp_path: Path) -> None:
    environment = {name: value for name, value in os.environ.items() if "TELEMETRY" not in name}
    environment |= {"HOME": str(tmp_path), "XDG_CACHE_HOME": str(tmp_path), "XDG_DATA_HOME": str(tmp_path)}
    subprocess.run([sys.executable, "-c", LOAD_A_MODEL], env=environment, check=True, timeout=60)
    assert list(tmp_path.rglob("*")) == []
