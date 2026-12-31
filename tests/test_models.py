from __future__ import annotations

import hashlib
import re
import socket
import threading
from pathlib import Path

import pytest

from voicenotes import models
from voicenotes.errors import ModelDownloadError, ModelMissing
from voicenotes.models import ModelFile, ModelSpec, ModelStore


def zeros(name: str, size: int) -> ModelFile:
    return ModelFile(name, size, hashlib.sha256(bytes(size)).hexdigest())


SPEC = ModelSpec(
    id="tiny",
    label="Tiny",
    role="speech",
    repo="someone/tiny",
    revision="abc",
    files=(zeros("config.json", 10), zeros("weights.bin", 990)),
    required=True,
)


@pytest.fixture
def store(tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the network was touched")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    return ModelStore(tmp_path / "models")


def pretend_hub(monkeypatch, contents=None, error=None, wait=None):
    calls = []

    def fetch(repo, name, *, revision, local_dir, token, tqdm_class):
        calls.append((repo, name, revision, token))
        size = next(file.size for file in SPEC.files if file.name == name)
        bar = tqdm_class(total=size, initial=0, unit="B")
        for _ in range(10):
            bar.update(size // 10)
            bar.update_transfer(size // 10)
        if wait is not None:
            wait()
        if error is not None:
            raise error
        (Path(local_dir) / name).write_bytes((contents or {}).get(name, bytes(size)))

    monkeypatch.setattr("huggingface_hub.hf_hub_download", fetch)
    return calls


def test_a_download_reports_real_progress_and_ends_ready(store, monkeypatch):
    calls = pretend_hub(monkeypatch)
    seen = []
    assert store.state(SPEC).state == "missing"
    folder = store.download(SPEC, seen.append)
    assert seen == sorted(seen)
    assert seen[0] == 0.0
    assert seen[-1] == 1.0
    assert len(seen) > 10
    assert store.state(SPEC).state == "ready"
    assert store.path(SPEC) == folder
    assert calls == [("someone/tiny", name, "abc", False) for name in ("config.json", "weights.bin")]


def test_a_download_tells_nobody_about_this_computer(store, monkeypatch):
    from huggingface_hub import constants
    from huggingface_hub.utils import build_hf_headers

    monkeypatch.setattr(constants, "HF_HUB_DISABLE_TELEMETRY", False)
    headers = []
    pretend_hub(monkeypatch, wait=lambda: headers.append(build_hf_headers(token=False)))
    store.download(SPEC)
    assert "authorization" not in headers[0]
    assert {part.split("/")[0] for part in headers[0]["user-agent"].split("; ")} == {
        "unknown",
        "hf_hub",
        "python",
    }


def test_a_second_download_only_fetches_what_is_missing(store, monkeypatch):
    calls = pretend_hub(monkeypatch)
    store.download(SPEC)
    (store.path(SPEC) / "config.json").unlink()
    calls.clear()
    seen = []
    store.download(SPEC, seen.append)
    assert [name for _, name, _, _ in calls] == ["config.json"]
    assert seen[0] == pytest.approx(0.99)


def test_a_missing_or_shortened_file_is_not_ready(store, monkeypatch):
    pretend_hub(monkeypatch)
    folder = store.download(SPEC)
    (folder / "weights.bin").write_bytes(b"short")
    assert store.state(SPEC).state == "missing"
    with pytest.raises(ModelMissing, match="Tiny is not downloaded yet"):
        store.path(SPEC)


@pytest.mark.parametrize(
    ("error", "message"),
    [(ConnectionError("no route"), "Is this computer online"), (OSError("disk trouble"), "disk trouble")],
)
def test_a_failed_download_says_why_and_can_be_repeated(store, monkeypatch, error, message):
    pretend_hub(monkeypatch, error=error)
    with pytest.raises(ModelDownloadError, match=message):
        store.download(SPEC)
    assert store.state(SPEC).state == "error"
    assert message in store.state(SPEC).error
    pretend_hub(monkeypatch)
    store.download(SPEC)
    assert store.state(SPEC).state == "ready"


@pytest.mark.parametrize("content", [bytes(500), b"x" * 990], ids=["cut off", "exchanged"])
def test_a_file_with_the_wrong_content_is_refused_and_removed(store, monkeypatch, content):
    pretend_hub(monkeypatch, contents={"weights.bin": content})
    with pytest.raises(ModelDownloadError, match=r"weights\.bin arrived damaged"):
        store.download(SPEC)
    assert store.state(SPEC).state == "error"
    pretend_hub(monkeypatch)
    store.download(SPEC)
    assert (store.path(SPEC) / "weights.bin").read_bytes() == bytes(990)


def test_every_file_in_the_catalogue_is_pinned():
    specs = [models.PARAKEET_MLX, models.PARAKEET_ONNX, models.VOICE_ENCODER, *models.catalogue()]
    for spec in specs:
        assert re.fullmatch(r"[0-9a-f]{40}", spec.revision)
        for file in spec.files:
            assert re.fullmatch(r"[0-9a-f]{64}", file.sha256)


def test_state_is_downloading_meanwhile_and_a_second_start_is_refused(store, monkeypatch):
    reached, release = threading.Event(), threading.Event()

    def wait():
        reached.set()
        assert release.wait(5)

    pretend_hub(monkeypatch, wait=wait)
    thread = threading.Thread(target=store.download, args=(SPEC,))
    thread.start()
    assert reached.wait(5)
    assert store.state(SPEC).state == "downloading"
    with pytest.raises(ModelDownloadError, match="already"):
        store.download(SPEC)
    release.set()
    thread.join(5)
    assert store.state(SPEC).state == "ready"


def test_a_full_disk_is_noticed_before_the_download(store, monkeypatch):
    calls = pretend_hub(monkeypatch)
    monkeypatch.setattr(models.shutil, "disk_usage", lambda _: type("Usage", (), {"free": 1000})())
    with pytest.raises(ModelDownloadError, match="are free"):
        store.download(SPEC)
    assert calls == []


@pytest.mark.parametrize(("apple", "speech"), [(True, "parakeet-v3-mlx"), (False, "parakeet-v3-onnx")])
def test_the_catalogue_fits_the_computer(monkeypatch, apple, speech):
    monkeypatch.setattr(models, "is_apple_silicon", lambda: apple)
    monkeypatch.setattr(models, "is_installed", lambda module: False)
    required = [spec for spec in models.catalogue() if spec.required]
    assert [spec.id for spec in required] == [speech, "redimnet2-b3"]
    monkeypatch.setattr(models, "is_installed", lambda module: True)
    offered = {spec.id for spec in models.catalogue()}
    assert ("insights" in offered) is apple
    assert "whisper-large-v3-turbo" in offered
