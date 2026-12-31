from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile

from voicenotes.audio import files
from voicenotes.audio.decode import load_audio
from voicenotes.audio.files import RecordingWriter, repair
from voicenotes.errors import AudioError, DiskFull
from voicenotes.types import SAMPLE_RATE

RECORDER = """
import sys, time
import numpy as np
from voicenotes.audio.files import RecordingWriter
writer = RecordingWriter(sys.argv[1])
rng = np.random.default_rng(0)
while True:
    writer.write(rng.normal(0, 0.1, 1600).astype(np.float32))
    print(writer.seconds, flush=True)
    time.sleep(0.001)
"""


def noise(seconds: float, level: float = 0.1) -> np.ndarray:
    return np.random.default_rng(0).normal(0, level, int(seconds * SAMPLE_RATE)).astype(np.float32)


def test_a_recording_comes_back_as_it_was_written(tmp_path):
    samples = np.clip(noise(3.3, 0.5), -1, 1)
    writer = RecordingWriter(tmp_path / "new" / "note.flac")
    for start in range(0, samples.size, 700):
        writer.write(samples[start : start + 700])
    assert writer.close() == pytest.approx(3.3)
    assert writer.close() == pytest.approx(3.3)
    np.testing.assert_allclose(load_audio(writer.path), samples, atol=1e-4)


def test_too_loud_samples_are_clipped_and_do_not_wrap_around(tmp_path):
    writer = RecordingWriter(tmp_path / "loud.flac")
    writer.write(np.full(SAMPLE_RATE, 1.7, dtype=np.float32))
    writer.close()
    assert load_audio(writer.path).min() > 0.99


def test_a_filling_disk_stops_in_time_and_the_file_stays_good(tmp_path, monkeypatch):
    writer = RecordingWriter(tmp_path / "note.flac")
    writer.write(noise(4.0))
    monkeypatch.setattr(files.shutil, "disk_usage", lambda _: type("Usage", (), {"free": 1000})())
    with pytest.raises(DiskFull):
        writer.write(noise(2.0))
    assert writer.close() == 6.0
    assert load_audio(writer.path).size == 6 * SAMPLE_RATE


@pytest.mark.parametrize(
    ("free", "error", "message"),
    [(10**12, AudioError, "could not be written to the disk"), (1000, DiskFull, "The disk is full")],
)
def test_a_failing_write_says_whether_the_disk_is_full(tmp_path, monkeypatch, free, error, message):
    writer = RecordingWriter(tmp_path / "note.flac")

    def refuse(samples):
        raise soundfile.LibsndfileError(2)

    monkeypatch.setattr(writer._file, "write", refuse)
    monkeypatch.setattr(files.shutil, "disk_usage", lambda _: type("Usage", (), {"free": free})())
    with pytest.raises(error, match=message):
        writer.write(noise(0.1))
    writer.close()


def killed_recording(path: Path, seconds: float) -> float:
    process = subprocess.Popen([sys.executable, "-c", RECORDER, str(path)], stdout=subprocess.PIPE, text=True)
    written = 0.0
    while written < seconds:
        written = float(process.stdout.readline())
    process.kill()
    rest = process.stdout.read().split("\n")
    process.wait()
    complete = [float(line) for line in rest[:-1] if line]
    return max([written, *complete])


def test_a_killed_recording_keeps_all_but_the_last_moment(tmp_path):
    path = tmp_path / "killed.flac"
    written = killed_recording(path, 12.0)
    rescued = repair(path)
    assert written - 1.0 < rescued <= written + 0.2
    assert soundfile.info(path).duration == pytest.approx(rescued)
    assert load_audio(path).size / SAMPLE_RATE == pytest.approx(rescued)
    assert repair(path) == pytest.approx(rescued)
    assert [file.name for file in tmp_path.iterdir()] == ["killed.flac"]


@pytest.mark.parametrize("content", [b"", b"fLaC", b"nonsense" * 100])
def test_nothing_to_rescue_is_zero_seconds(tmp_path, content):
    path = tmp_path / "broken.flac"
    path.write_bytes(content)
    assert repair(path) == 0.0
    assert path.read_bytes() == content
