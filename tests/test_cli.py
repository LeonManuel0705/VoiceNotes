from __future__ import annotations

import http.client
import http.server
import io
import json
import signal
import threading
from pathlib import Path

import pytest
from conftest import SPOKEN_LANGUAGES, FakeBackend, analysis_of, spoken, unit, wait_for, write_tone

from voicenotes.cli import main
from voicenotes.cli import serve as serving
from voicenotes.cli import transcribe as transcribing
from voicenotes.cli.doctor import check_microphone, check_models, check_sqlite, check_summaries
from voicenotes.cli.terminal import CommandError, ProgressLine
from voicenotes.config import Paths
from voicenotes.errors import MicrophoneError, NoSpeech
from voicenotes.models import ModelStore
from voicenotes.services import Services
from voicenotes.services.lock import AlreadyRunning, InstanceLock
from voicenotes.store import Conflict, Library
from voicenotes.web.app import create_app
from voicenotes.web.server import bind, build_server


@pytest.fixture
def local(monkeypatch: pytest.MonkeyPatch) -> FakeBackend:
    backend = FakeBackend()
    monkeypatch.setattr(transcribing, "local_backend", lambda paths: backend)
    return backend


def forbid_browser(url: str) -> None:
    raise AssertionError(f"The browser must stay closed, but {url} was opened.")


def test_text_goes_to_standard_output(
    local: FakeBackend, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["transcribe", str(write_tone(tmp_path / "Bio.flac"))]) == 0
    printed = capsys.readouterr()
    assert "Fotosynthese" in printed.out
    assert printed.err == ""


def test_the_ending_of_the_output_decides_the_format(local: FakeBackend, tmp_path: Path) -> None:
    source, target = write_tone(tmp_path / "Bio.flac"), tmp_path / "Bio.json"
    assert main(["transcribe", str(source), "--output", str(target), "--language", "DE"]) == 0
    assert json.loads(target.read_text())["title"] == "Bio"
    assert local.analysed[0]["language"] == "de"


def test_several_files_go_into_a_folder(local: FakeBackend, tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    files = [write_tone(tmp_path / "Bio.flac"), write_tone(tmp_path / "a" / "Bio.flac")]
    target = tmp_path / "out"
    assert main(["transcribe", *map(str, files), "--format", "srt", "--output", str(target)]) == 0
    assert sorted(path.name for path in target.iterdir()) == ["Bio (2).srt", "Bio.srt"]


def test_several_files_do_not_fit_into_one(
    local: FakeBackend, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files = [str(write_tone(tmp_path / name)) for name in ("Bio.flac", "Physik.flac")]
    existing = tmp_path / "Liste"
    existing.write_text("schon da")
    for target in (tmp_path / "beide.docx", tmp_path / "BEIDE.TXT", existing):
        assert main(["transcribe", *files, "--output", str(target)]) == 1
        printed = capsys.readouterr().err
        assert "For several files --output is a folder" in printed
        assert "--format" in printed
        assert not target.is_dir()
    assert local.analysed == []
    (tmp_path / "alle.docx").mkdir()
    for folder in ("alle.docx", "Schuljahr 26.27"):
        assert main(["transcribe", *files, "--format", "md", "--output", str(tmp_path / folder)]) == 0
        assert sorted(path.name for path in (tmp_path / folder).iterdir()) == ["Bio.md", "Physik.md"]


def test_every_language_of_the_model_can_be_named(local: FakeBackend, tmp_path: Path) -> None:
    source = str(write_tone(tmp_path / "Bio.flac"))
    for code in SPOKEN_LANGUAGES.split():
        assert main(["transcribe", source, "--language", code, "--output", str(tmp_path / code)]) == 0
    assert [options["language"] for options in local.analysed] == SPOKEN_LANGUAGES.split()


def test_one_bad_file_does_not_stop_the_others(
    local: FakeBackend, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good = write_tone(tmp_path / "Bio.flac")
    bad = tmp_path / "kaputt.mp3"
    bad.write_bytes(b"no audio" * 100)
    assert main(["transcribe", str(tmp_path / "fehlt.mp3"), str(bad), str(good)]) == 1
    printed = capsys.readouterr()
    assert "Fotosynthese" in printed.out
    assert "there is no such file" in printed.err
    assert "kaputt.mp3" in printed.err


def test_only_keeps_one_saved_voice(
    local: FakeBackend, paths: Paths, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    library = Library(paths.database)
    note_id = library.create_note(title="x", source="file", status="processing")["id"]
    library.save_analysis(
        note_id, analysis_of(spoken(0, 5, "Hallo"), embeddings={0: unit(1, 0, 0)}), encoder="fake-voices"
    )
    voice = library.remember_speaker(note_id, library.note(note_id)["speakers"][0]["id"], "Frau Lindner")
    library.close()
    local.analysis = analysis_of(*local.analysis.segments, voices={0: voice["id"]})
    source = str(write_tone(tmp_path / "Bio.flac"))
    assert main(["transcribe", source, "--only", "frau lindner"]) == 0
    printed = capsys.readouterr().out
    assert "Fotosynthese" in printed
    assert "Brauchen" not in printed
    assert main(["transcribe", source, "--only", "Herr Niemand"]) == 1
    assert "Saved voices: Frau Lindner" in capsys.readouterr().err
    local.analysis = analysis_of(spoken(0, 1, "Hallo", 1))
    assert main(["transcribe", source, "--only", "Frau Lindner"]) == 1
    assert "does not speak in this file" in capsys.readouterr().err


def test_transcribe_explains_what_is_missing(
    local: FakeBackend, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = str(write_tone(tmp_path / "Bio.flac"))
    assert main(["transcribe", source, "--format", "pdf"]) == 1
    assert "--output" in capsys.readouterr().err
    assert main(["transcribe", source, "--output", str(tmp_path / "x.xyz")]) == 1
    assert ".xyz is not a known format" in capsys.readouterr().err
    local.missing = Conflict("Parakeet v3 is not downloaded yet (2509 MB).", "models_missing")
    assert main(["transcribe", source]) == 1
    assert "voicenotes models download" in capsys.readouterr().err


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["serve", "--port", "0"],
        ["serve", "--port", "x"],
        ["transcribe"],
        ["transcribe", "a", "--language", "deutsch"],
    ],
)
def test_wrong_usage_exits_with_two(arguments: list[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(arguments)
    assert stopped.value.code == 2


def test_progress_only_shows_on_a_terminal() -> None:
    class Terminal(io.StringIO):
        def isatty(self) -> bool:
            return True

    screen, pipe = Terminal(), io.StringIO()
    for stream in (screen, pipe):
        line = ProgressLine("Bio.flac", stream)
        line.update("listening", 0.5)
        line.clear()
    assert " 50%" in screen.getvalue()
    assert pipe.getvalue() == ""


def test_import_legacy_reports_a_missing_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["import-legacy", str(tmp_path / "nothing.db")]) == 1
    assert "There is no file" in capsys.readouterr().err


def test_models_and_doctor_show_what_is_missing(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["models"]) == 0
    assert "missing" in capsys.readouterr().out
    assert main(["models", "download", "gpt"]) == 1
    assert "Unknown model gpt" in capsys.readouterr().err
    assert main(["doctor"]) == 1
    printed = capsys.readouterr().out
    assert "Run: voicenotes models download" in printed
    assert "Disk space" in printed
    assert not Paths.resolve().home.joinpath("library.db").exists()


def test_hints_name_the_command_that_was_used(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("VOICENOTES_COMMAND", "./start.sh")
    main(["doctor"])
    assert "Run: ./start.sh models download" in capsys.readouterr().out


def no_audio_system() -> list[dict]:
    raise MicrophoneError("PortAudio is missing.")


def test_doctor_says_what_to_do_about_every_gap(tmp_path: Path) -> None:
    gaps = [
        check_sqlite((3, 40, 1)),
        check_microphone(list),
        check_microphone(no_audio_system),
        *check_models(ModelStore(tmp_path)),
        *check_summaries(True, False),
    ]
    assert all(gap.state != "ok" for gap in gaps)
    assert all(any(word in gap.detail for word in ("Install", "Connect", "Run:")) for gap in gaps)
    assert not any("\n" in gap.detail for gap in gaps)
    assert check_summaries(True, True) == check_summaries(False, False) == []


def test_doctor_names_the_microphone() -> None:
    found = check_microphone(lambda: [{"name": "Eingebaut", "default": True}])
    assert (found.state, found.detail) == ("ok", "Eingebaut (1 found)")


def test_a_taken_port_is_explained_and_nothing_opens(capsys: pytest.CaptureFixture[str]) -> None:
    listener = bind("127.0.0.1", 0)
    port = listener.getsockname()[1]
    try:
        assert main(["serve", "--demo", "--port", str(port)], open_browser=forbid_browser) == 1
    finally:
        listener.close()
    assert f"Port {port} is used by another program" in capsys.readouterr().err


def test_a_library_belongs_to_one_server(paths: Paths, capsys: pytest.CaptureFixture[str]) -> None:
    lock = InstanceLock(paths.lock)
    paths.port.write_text("5999")
    with pytest.raises(AlreadyRunning):
        InstanceLock(paths.lock)
    assert main(["serve", "--port", str(free_port())], open_browser=forbid_browser) == 1
    assert (
        f"already running at\nhttp://127.0.0.1:5999/?key={paths.key.read_text()}" in capsys.readouterr().err
    )
    paths.port.unlink()
    assert main(["serve", "--port", str(free_port())], open_browser=forbid_browser) == 1
    assert "already running. Its terminal window shows the address." in capsys.readouterr().err
    lock.release()
    InstanceLock(paths.lock).release()


def test_the_demo_refuses_a_real_library(paths: Paths, capsys: pytest.CaptureFixture[str]) -> None:
    library = Library(paths.demo.ensure().database)
    library.create_note(title="Echt", source="file", status="ready")
    library.close()
    assert main(["serve", "--demo", "--port", str(free_port())], open_browser=forbid_browser) == 1
    assert "real notes" in capsys.readouterr().err


@pytest.mark.parametrize("quiet", [True, False])
def test_serve_opens_the_browser_only_when_wanted(
    paths: Paths, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], quiet: bool
) -> None:
    monkeypatch.setattr(serving, "choose_backend", lambda paths, demo: FakeBackend())
    handlers: dict[int, object] = {}
    monkeypatch.setattr(signal, "signal", lambda number, handler: handlers.setdefault(number, handler))
    opened: list[str] = []
    port = free_port()
    arguments = ["serve", "--port", str(port), *(["--no-browser"] if quiet else [])]
    codes: list[int] = []
    thread = threading.Thread(
        target=lambda: codes.append(main(arguments, open_browser=opened.append)), daemon=True
    )
    thread.start()
    wait_for(lambda: serving.who_answers(f"http://127.0.0.1:{port}"))
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    link = f"http://127.0.0.1:{port}/?key={paths.key.read_text()}"
    connection.request("GET", "/api/notes")
    assert json.load(connection.getresponse())["error"]["code"] == "key_required"
    connection.request("GET", f"/?key={paths.key.read_text()}")
    welcome = connection.getresponse()
    welcome.read()
    cookie = welcome.headers["Set-Cookie"].split(";")[0]
    connection.request("GET", "/api/notes", headers={"Cookie": cookie})
    assert json.load(connection.getresponse()) == {"notes": []}
    assert link in capsys.readouterr().out
    assert main(["serve", "--port", str(port)], open_browser=forbid_browser) == 1
    assert link in capsys.readouterr().err
    handlers[signal.SIGTERM]()
    thread.join(5)
    assert codes == [0]
    assert opened == ([] if quiet else [link])


@pytest.mark.parametrize(
    ("running_demo", "starting_demo", "elsewhere", "expected"),
    [
        (True, False, False, "The VoiceNotes demo is already running at {url}. Stop it with Ctrl+C"),
        (True, True, False, "The VoiceNotes demo is already running at {url}. Stop it with Ctrl+C"),
        (False, True, False, "VoiceNotes is already running at {url}. Stop it with Ctrl+C"),
        (False, True, True, "VoiceNotes is already running at {url}. Stop it with Ctrl+C"),
        (False, False, True, "VoiceNotes is already running at {url} with another library or for another"),
    ],
)
def test_a_port_with_another_voicenotes_names_both_ways_out(
    tmp_path: Path,
    paths: Paths,
    capsys: pytest.CaptureFixture[str],
    running_demo: bool,
    starting_demo: bool,
    elsewhere: bool,
    expected: str,
) -> None:
    backend = FakeBackend()
    backend.demo = running_demo
    services = Services(Paths(tmp_path / "other").ensure(), backend)
    port = free_port()
    server = build_server(
        create_app(services, key=None if running_demo else "k" * 43), bind("127.0.0.1", port)
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    own = paths.demo.ensure() if starting_demo else paths
    lock = InstanceLock(own.lock) if elsewhere else None
    own.port.write_text(str(port + 5))
    try:
        demo = ["--demo"] if starting_demo else []
        assert main(["serve", *demo, "--port", str(port)], open_browser=forbid_browser) == 1
    finally:
        server.shutdown()
        thread.join(5)
        server.server_close()
        services.close()
        if lock:
            lock.release()
    printed = capsys.readouterr().err
    assert expected.format(url=f"http://127.0.0.1:{port}") in printed
    assert " ".join(["voicenotes serve", *demo, "--port", str(port + 1)]) in printed
    assert "key=" not in printed


def free_port() -> int:
    listener = bind("127.0.0.1", 0)
    port = listener.getsockname()[1]
    listener.close()
    return port


def test_the_demo_refuses_an_unknown_notice(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(serving.TROUBLE_VARIABLE, "loud")
    with pytest.raises(CommandError, match="silent, switched, searching"):
        serving.choose_backend(Paths(tmp_path), demo=True)
    assert list(tmp_path.iterdir()) == []


def test_the_demo_lives_beside_the_real_library(paths: Paths, monkeypatch: pytest.MonkeyPatch) -> None:
    library = Library(paths.database)
    library.create_note(title="Echt", source="file", status="ready")
    library.close()
    used: list[Path] = []

    def stop(paths: Paths, demo: bool) -> None:
        used.append(paths.home)
        raise NoSpeech("enough")

    monkeypatch.setattr(serving, "choose_backend", stop)
    assert main(["serve", "--demo", "--port", str(free_port())], open_browser=forbid_browser) == 1
    assert used == [paths.home / "demo"]
    assert not paths.demo.key.exists()


def test_a_proxy_is_not_asked_about_the_own_port(monkeypatch: pytest.MonkeyPatch) -> None:
    class Proxy(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"engine": 1}')

        def log_message(self, *_: object) -> None:
            return None

    proxy = http.server.HTTPServer(("127.0.0.1", 0), Proxy)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    monkeypatch.setenv("http_proxy", f"http://127.0.0.1:{proxy.server_port}")
    assert serving.who_answers(f"http://127.0.0.1:{free_port()}") is None
    proxy.shutdown()
    proxy.server_close()


@pytest.mark.skipif(not hasattr(signal, "SIGHUP"), reason="Windows closes its terminals differently")
def test_closing_the_terminal_ends_the_server_unless_nohup_forbids_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert serving.ending_signals() == [signal.SIGTERM, signal.SIGHUP]
    monkeypatch.setattr(signal, "getsignal", lambda number: signal.SIG_IGN)
    assert serving.ending_signals() == [signal.SIGTERM]
