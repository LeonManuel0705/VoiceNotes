from __future__ import annotations

import errno
import io
import zipfile
from pathlib import Path

import pytest
from conftest import LESSON, SPOKEN_LANGUAGES, Browser, FakeBackend, add_note, names, wait_for, write_tone

from voicenotes.errors import (
    DiskFull,
    MicrophoneError,
    ModelDownloadError,
    ModelMissing,
    VoiceNotesError,
)
from voicenotes.services import Services, Upload
from voicenotes.web.api import imports


def test_status_describes_the_server(browser: Browser) -> None:
    status = browser.get("/api/status").json
    assert set(status) == {"version", "demo", "engine", "recording", "models", "jobs"}
    assert status["recording"] is None


def test_a_whole_recording_through_the_api(
    services: Services, browser: Browser, backend: FakeBackend
) -> None:
    assert browser.get("/api/recording").json is None
    started = browser.post("/api/recording", {"language": "de"})
    assert started.status_code == 201
    assert set(started.json) == {"note_id", "state", "elapsed", "language", "folder_id", "notice", "segments"}
    backend.sessions[0].hear(2)
    assert browser.post("/api/recording/pause").json["state"] == "paused"
    assert browser.post("/api/recording/resume").json["state"] == "recording"
    assert browser.get("/api/status").json["recording"]["elapsed"] == 2.0
    stopped = browser.post("/api/recording/stop")
    assert (stopped.status_code, stopped.json["status"]) == (202, "processing")
    assert services.wait_until_done(5)
    assert browser.get(f"/api/notes/{stopped.json['id']}").json["status"] == "ready"
    assert browser.post("/api/recording/stop").json["error"]["code"] == "no_recording"


def test_discarding_a_recording(browser: Browser) -> None:
    browser.post("/api/recording")
    assert browser.delete("/api/recording").status_code == 204
    assert browser.get("/api/notes").json == {"notes": []}


def test_import_streams_files_and_answers_with_notes(services: Services, browser: Browser, tmp_path) -> None:
    folder = services.library.create_folder("Bio")["id"]
    data = write_tone(tmp_path / "a.flac").read_bytes()
    response = browser.post(
        "/api/import",
        data={
            "files": [(io.BytesIO(data), "../../Stunde 1.flac"), (io.BytesIO(data), "Übung.flac")],
            "folder_id": str(folder),
            "language": "de",
        },
    )
    assert response.status_code == 202
    assert names(response.json["notes"]) == ["Stunde 1", "Übung"]
    assert services.wait_until_done(5)
    assert {note["status"] for note in browser.get(f"/api/notes?folder={folder}").json["notes"]} == {"ready"}
    assert list(services.incoming.iterdir()) == []
    assert all(path.parent == services.paths.recordings for path in services.paths.recordings.iterdir())


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"files": (io.BytesIO(b""), "")},
        {"files": (io.BytesIO(b"x"), "a.mp3"), "folder_id": "abc"},
        {"files": (io.BytesIO(b"x"), "a.mp3"), "language": "../de"},
    ],
)
def test_a_bad_import_leaves_no_files(services: Services, browser: Browser, data: dict) -> None:
    assert browser.post("/api/import", data=data, content_type="multipart/form-data").status_code == 400
    assert list(services.incoming.iterdir()) == []
    assert services.library.list_notes() == []


def test_import_into_a_missing_folder_leaves_no_files(services: Services, browser: Browser) -> None:
    response = browser.post("/api/import", data={"files": (io.BytesIO(b"x"), "a.mp3"), "folder_id": "77"})
    assert response.status_code == 404
    assert list(services.incoming.iterdir()) + list(services.paths.recordings.iterdir()) == []


def test_uploads_have_a_limit(services: Services, browser: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(imports, "LARGEST_UPLOAD", 1000)
    response = browser.post("/api/import", data={"files": (io.BytesIO(b"x" * 5000), "a.mp3")})
    assert (response.status_code, response.json["error"]["code"]) == (413, "too_large")
    assert list(services.incoming.iterdir()) == []


def test_large_uploads_are_allowed_beyond_the_json_limit(services: Services, browser: Browser) -> None:
    response = browser.post("/api/import", data={"files": (io.BytesIO(b"x" * 3_000_000), "a.mp3")})
    assert response.status_code == 202


def test_a_full_disk_is_reported_before_the_upload(browser: Browser, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(imports, "SPARE_BYTES", 10**18)
    response = browser.post("/api/import", data={"files": (io.BytesIO(b"x"), "a.mp3")})
    assert (response.status_code, response.json["error"]["code"]) == (507, "disk_full")


def test_audio_answers_ranges(services: Services, browser: Browser) -> None:
    note_id = add_note(services)
    whole = browser.get(f"/api/notes/{note_id}/audio")
    assert (whole.status_code, whole.mimetype) == (200, "audio/flac")
    assert whole.headers["Accept-Ranges"] == "bytes"
    part = browser.client.get(
        f"/api/notes/{note_id}/audio", base_url="http://localhost:5252", headers={"Range": "bytes=10-19"}
    )
    assert part.status_code == 206
    assert part.data == whole.data[10:20]
    assert part.headers["Content-Range"] == f"bytes 10-19/{len(whole.data)}"
    beyond = browser.client.get(
        f"/api/notes/{note_id}/audio", base_url="http://localhost:5252", headers={"Range": "bytes=99999999-"}
    )
    assert beyond.status_code == 416


def test_peaks_have_the_requested_length(services: Services, browser: Browser) -> None:
    note_id = add_note(services)
    assert len(browser.get(f"/api/notes/{note_id}/peaks").json["peaks"]) == 600
    peaks = browser.get(f"/api/notes/{note_id}/peaks?n=50").json["peaks"]
    assert len(peaks) == 50
    assert all(0 <= peak <= 1 for peak in peaks)
    for wrong in ("0", "-3", "abc", "1e9", "99999999", "٣٠"):
        assert browser.get(f"/api/notes/{note_id}/peaks?n={wrong}").status_code == 400


def test_notes_can_be_changed_deleted_and_restored(services: Services, browser: Browser) -> None:
    note_id = add_note(services)
    folder = browser.post("/api/folders", {"name": "Bio"}).json["id"]
    changed = browser.patch(
        f"/api/notes/{note_id}", {"title": "Neu", "folder_id": folder, "tags": ["Klausur"]}
    )
    assert (changed.json["title"], changed.json["folder_id"], changed.json["tags"]) == (
        "Neu",
        folder,
        ["Klausur"],
    )
    assert browser.patch(f"/api/notes/{note_id}", {"folder_id": None}).json["folder_id"] is None
    assert browser.get("/api/tags").json == {"tags": [{"name": "Klausur", "notes": 1}]}
    assert browser.delete(f"/api/notes/{note_id}").status_code == 204
    assert browser.get(f"/api/notes/{note_id}").status_code == 404
    assert names(browser.get("/api/notes?deleted=1").json["notes"]) == ["Neu"]
    assert browser.post(f"/api/notes/{note_id}/restore").json["title"] == "Neu"


@pytest.mark.parametrize(
    "body",
    [
        {"title": ""},
        {"title": "   "},
        {"title": 5},
        {"title": None},
        {"title": "x" * 201},
        {"folder_id": "1"},
        {"folder_id": True},
        {"folder_id": -1},
        {"folder_id": 10**30},
        {"tags": "Klausur"},
        {"tags": [1]},
        {"tags": ["x"] * 51},
        {"status": "ready"},
        [],
        "text",
    ],
)
def test_bad_changes_are_explained(services: Services, browser: Browser, body: object) -> None:
    note_id = add_note(services)
    response = browser.patch(f"/api/notes/{note_id}", body)
    assert response.status_code == 400
    assert response.json["error"]["code"] == "invalid"
    assert response.json["error"]["message"]


def test_broken_bodies_get_the_error_shape(browser: Browser) -> None:
    broken = browser.send("POST", "/api/folders", data="{", content_type="application/json")
    assert (broken.status_code, broken.json["error"]["code"]) == (400, "invalid")
    text = browser.send("POST", "/api/folders", data="{}", content_type="text/plain")
    assert (text.status_code, text.json["error"]["code"]) == (415, "unsupported_media_type")
    huge = browser.send("POST", "/api/folders", data="x" * 2_100_000, content_type="application/json")
    assert (huge.status_code, huge.json["error"]["code"]) == (413, "too_large")
    wrong = browser.send("PUT", "/api/folders")
    assert (wrong.status_code, wrong.json["error"]["code"]) == (405, "method_not_allowed")
    assert browser.get("/api/nothing").json["error"]["code"] == "not_found"


def test_search_through_the_api(services: Services, browser: Browser) -> None:
    add_note(services)
    found = browser.get("/api/notes?q=sauerstoff").json["notes"]
    assert found[0]["matches"][0]["start"] == 8.0
    assert "matches" not in browser.get("/api/notes").json["notes"][0]
    assert browser.get("/api/notes", query_string={"q": '"-OR('}).json == {"notes": []}
    assert browser.get("/api/notes", query_string={"q": "x" * 501}).status_code == 400


def test_segments_and_speakers(services: Services, browser: Browser) -> None:
    note_id = add_note(services)
    note = browser.get(f"/api/notes/{note_id}").json
    teacher, student = (speaker["id"] for speaker in note["speakers"])
    segment = note["segments"][1]["id"]
    edited = browser.patch(f"/api/segments/{segment}", {"text": "Neu", "speaker_id": teacher}).json
    assert (edited["text"], edited["speaker_id"], edited["edited"]) == ("Neu", teacher, True)
    assert (note["segments"][1]["moved"], edited["moved"]) == (False, True)
    assert browser.patch(f"/api/segments/{segment}", {"speaker_id": student}).json["moved"] is False
    assert note["example"] is False
    assert browser.post(f"/api/segments/{segment}/revert").json["edited"] is False
    base = f"/api/notes/{note_id}/speakers"
    renamed = browser.patch(f"{base}/{student}", {"label": "Mira", "color": 7, "hidden": True}).json[
        "speakers"
    ][1]
    assert (renamed["label"], renamed["color"], renamed["hidden"]) == ("Mira", 7, True)
    assert browser.patch(f"{base}/{student}", {"color": 8}).status_code == 400
    assert browser.patch(f"{base}/{student}", {"hidden": "yes"}).status_code == 400
    assert browser.post(f"{base}/{teacher}/focus", {}).status_code == 400
    focused = browser.post(f"{base}/{teacher}/focus", {"on": True}).json["speakers"]
    assert [speaker["hidden"] for speaker in focused] == [False, True]
    voice = browser.post(f"{base}/{teacher}/remember", {"name": "Frau Lindner"})
    assert voice.status_code == 201
    assert set(voice.json) == {"id", "name", "color", "seconds", "created_at"}
    assert len(browser.post(f"{base}/{student}/merge", {"into": teacher}).json["speakers"]) == 1
    voice_path = f"/api/voices/{voice.json['id']}"
    assert browser.patch(voice_path, {"name": "Lindner", "color": 3}).json["color"] == 3
    assert browser.get(f"/api/notes/{note_id}").json["speakers"][0]["label"] == "Lindner"
    assert browser.delete(voice_path).status_code == 204
    assert browser.get("/api/voices").json == {"voices": []}


def test_folders_vocabulary_and_settings(browser: Browser) -> None:
    parent = browser.post("/api/folders", {"name": "Schule"}).json
    assert parent == {"id": parent["id"], "name": "Schule", "parent_id": None, "notes": 0}
    child = browser.post("/api/folders", {"name": "Bio", "parent_id": parent["id"]}).json
    assert browser.patch(f"/api/folders/{parent['id']}", {"parent_id": child["id"]}).status_code == 400
    assert browser.delete(f"/api/folders/{parent['id']}").status_code == 204
    assert names(browser.get("/api/folders").json["folders"], "name") == ["Bio"]
    entry = browser.post("/api/vocabulary", {"heard": "rubisko", "written": "RuBisCO"})
    assert entry.status_code == 201
    assert browser.get("/api/vocabulary").json == {"vocabulary": [entry.json]}
    assert browser.delete(f"/api/vocabulary/{entry.json['id']}").status_code == 204
    assert browser.delete(f"/api/vocabulary/{entry.json['id']}").status_code == 404
    assert browser.patch("/api/settings", {"theme": "dark"}).json["theme"] == "dark"
    assert browser.patch("/api/settings", {"theme": "neon"}).status_code == 400


@pytest.mark.parametrize("export_format", ["docx", "pdf", "md", "txt", "srt", "vtt", "json"])
def test_exports_are_downloads(services: Services, browser: Browser, export_format: str) -> None:
    note_id = add_note(services, title="Übung 1")
    response = browser.get(f"/api/notes/{note_id}/export?format={export_format}")
    assert response.status_code == 200
    assert response.headers["Content-Disposition"].startswith("attachment")
    assert response.data


def test_exports_leave_hidden_speakers_out_unless_asked(services: Services, browser: Browser) -> None:
    note_id = add_note(services)
    student = services.library.note(note_id)["speakers"][1]["id"]
    browser.patch(f"/api/notes/{note_id}/speakers/{student}", {"hidden": True})
    path = f"/api/notes/{note_id}/export?format=txt"
    assert "Brauchen" not in browser.get(path).get_data(as_text=True)
    assert "Brauchen" in browser.get(f"{path}&all=1").get_data(as_text=True)
    assert browser.get(f"/api/notes/{note_id}/export?format=exe").status_code == 400


def test_a_folder_downloads_as_one_archive(services: Services, browser: Browser) -> None:
    folder = services.library.create_folder("Bio")["id"]
    services.library.update_note(add_note(services), {"folder_id": folder})
    response = browser.get(f"/api/folders/{folder}/export?format=md")
    assert response.mimetype == "application/zip"
    assert zipfile.ZipFile(io.BytesIO(response.data)).namelist() == ["Biologie.md"]


def test_insights_and_retranscribe_answer_at_once(services: Services, browser: Browser) -> None:
    note_id = add_note(services)
    assert browser.post(f"/api/notes/{note_id}/insights").status_code == 202
    assert services.wait_until_done(5)
    assert browser.get(f"/api/notes/{note_id}").json["insights"]["model"] == "fake"
    again = browser.post(f"/api/notes/{note_id}/retranscribe", {"language": "en"})
    assert (again.status_code, again.json["status"]) == (202, "processing")
    assert services.wait_until_done(5)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/notes/99"),
        ("GET", "/api/notes/99/audio"),
        ("GET", "/api/notes/99/peaks"),
        ("GET", "/api/notes/99/export?format=txt"),
        ("POST", "/api/notes/99/insights"),
        ("POST", "/api/notes/99/restore"),
        ("DELETE", "/api/folders/99"),
        ("GET", "/api/folders/99/export?format=txt"),
        ("POST", "/api/segments/99/revert"),
        ("DELETE", "/api/voices/99"),
    ],
)
def test_missing_things_are_not_found(browser: Browser, method: str, path: str) -> None:
    response = browser.send(method, path)
    assert (response.status_code, response.json["error"]["code"]) == (404, "not_found")


def test_an_upload_that_breaks_off_leaves_no_file(services: Services, browser: Browser) -> None:
    body = b'--x\r\nContent-Disposition: form-data; name="files"; filename="a.mp3"\r\n\r\n' + b"x" * 100_000
    response = browser.send(
        "POST",
        "/api/import",
        input_stream=io.BytesIO(body),
        content_type="multipart/form-data; boundary=x",
        content_length=5_000_000,
    )
    assert response.status_code == 400
    assert list(services.incoming.iterdir()) == []
    assert services.library.list_notes() == []


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (MicrophoneError("No microphone."), 409, "microphone"),
        (DiskFull("The disk is full."), 507, "disk_full"),
        (ModelMissing("Parakeet is missing."), 409, "models_missing"),
        (ModelDownloadError("Offline."), 409, "download_failed"),
        (VoiceNotesError("Odd."), 409, "failed"),
    ],
)
def test_every_known_error_keeps_its_code(
    browser: Browser, backend: FakeBackend, error: Exception, status: int, code: str
) -> None:
    backend.start_error = error
    response = browser.post("/api/recording")
    assert (response.status_code, response.json["error"]["code"]) == (status, code)
    assert response.json["error"]["message"] == str(error)
    assert browser.get("/api/notes").json == {"notes": []}


def test_a_missing_sound_system_is_an_answer_too(
    browser: Browser, backend: FakeBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail() -> None:
        raise MicrophoneError("PortAudio is missing.")

    monkeypatch.setattr(backend, "devices", fail)
    assert browser.get("/api/devices").json["error"]["code"] == "microphone"


def test_a_microphone_is_chosen_by_name(browser: Browser, backend: FakeBackend) -> None:
    assert browser.get("/api/devices").json == {"devices": [{"name": "Fake", "default": True}]}
    assert browser.patch("/api/settings", {"device": "USB Mic"}).json["device"] == "USB Mic"
    assert browser.post("/api/recording").json["notice"] is None
    browser.delete("/api/recording")
    assert browser.post("/api/recording", {"device": "Headset"}).status_code == 201
    browser.delete("/api/recording")
    assert backend.devices_asked == ["USB Mic", "Headset"]
    for wrong in (3, "", "x" * 201):
        assert browser.post("/api/recording", {"device": wrong}).status_code == 400
        assert browser.patch("/api/settings", {"device": wrong}).status_code == 400


def test_every_language_of_the_model_can_be_chosen(
    services: Services, browser: Browser, backend: FakeBackend
) -> None:
    note_id = add_note(services)
    for code in SPOKEN_LANGUAGES.split():
        assert browser.patch("/api/settings", {"speech_language": code}).json["speech_language"] == code
        assert browser.post(f"/api/notes/{note_id}/retranscribe", {"language": code}).status_code == 202
        assert services.wait_until_done(5)
        assert backend.analysed[-1]["language"] == code
        assert browser.post("/api/recording", {"language": code}).json["language"] == code
        browser.delete("/api/recording")
    for wrong in ("DE", "deut", "d", "d3", "ä"):
        assert browser.patch("/api/settings", {"speech_language": wrong}).status_code == 400
        assert browser.post(f"/api/notes/{note_id}/retranscribe", {"language": wrong}).status_code == 400


def test_a_new_transcription_asks_before_it_replaces_edits(services: Services, browser: Browser) -> None:
    note_id = add_note(services)
    segment = browser.get(f"/api/notes/{note_id}").json["segments"][0]
    browser.patch(f"/api/segments/{segment['id']}", {"text": "Von Hand."})
    path = f"/api/notes/{note_id}/retranscribe"
    for body in (None, {}, {"discard_edits": False}):
        response = browser.post(path, body)
        assert (response.status_code, response.json["error"]["code"]) == (409, "has_edits")
    assert browser.post(path, {"discard_edits": "yes"}).status_code == 400
    assert browser.post(path, {"discard_edits": True}).status_code == 202


@pytest.mark.parametrize(
    "path", ["/api/notes", "/api/notes/{}/audio", "/api/notes/{}/export?format=pdf", "/api/nothing"]
)
def test_the_browser_stores_nothing_private(services: Services, browser: Browser, path: str) -> None:
    assert browser.get(path.format(add_note(services))).headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize(
    ("method", "path", "body", "status"),
    [
        ("GET", f"/api/notes/{'9' * 40}", None, 404),
        ("DELETE", f"/api/folders/{'9' * 40}", None, 404),
        ("GET", f"/api/notes/{'9' * 5000}", None, 404),
        ("PATCH", "/api/notes/1", '{"title": "\\ud800"}', 400),
        ("PATCH", "/api/notes/1", '{"tags": ["\\ud800"]}', 400),
        ("PATCH", "/api/notes/1", '{"\\ud800": 1}', 400),
        ("PATCH", "/api/settings", '{"device": "\\ud800"}', 400),
        ("POST", "/api/folders", "[" * 100_000 + "]" * 100_000, 400),
    ],
)
def test_absurd_input_is_no_internal_error(
    browser: Browser, method: str, path: str, body: str | None, status: int
) -> None:
    response = browser.send(method, path, data=body, content_type="application/json")
    assert response.status_code == status
    assert response.json["error"]["code"] == ("not_found" if status == 404 else "invalid")


def test_a_full_disk_is_named_wherever_it_happens(
    services: Services, browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(name: str, parent_id: int | None = None) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(services.library, "create_folder", fail)
    response = browser.post("/api/folders", {"name": "Bio"})
    assert (response.status_code, response.json["error"]["code"]) == (507, "disk_full")


def test_one_empty_file_does_not_stop_the_others(
    services: Services, browser: Browser, tmp_path: Path
) -> None:
    sound = write_tone(tmp_path / "a.flac").read_bytes()
    files = [(io.BytesIO(sound), "a.flac"), (io.BytesIO(b""), "leer.m4a"), (io.BytesIO(sound), "b.flac")]
    response = browser.post("/api/import", data={"files": files}, content_type="multipart/form-data")
    assert (response.status_code, len(response.json["notes"])) == (202, 3)
    assert services.wait_until_done(5)
    notes = {note["title"]: note for note in browser.get("/api/notes").json["notes"]}
    assert (notes["leer"]["status"], notes["leer"]["error_code"]) == ("failed", "damaged")
    assert notes["a"]["status"] == notes["b"]["status"] == "ready"


def test_why_a_recording_broke_off_can_be_dismissed(services: Services, browser: Browser) -> None:
    note_id = add_note(services)
    services.library.update_note(note_id, {"broke_off": "microphone"})
    path = f"/api/notes/{note_id}"
    assert browser.get(path).json["broke_off"] == "microphone"
    assert browser.patch(path, {"broke_off": "failed"}).status_code == 400
    assert browser.patch(path, {"broke_off": None}).json["broke_off"] is None


def test_the_status_lists_open_jobs(
    services: Services, browser: Browser, backend: FakeBackend, tmp_path: Path
) -> None:
    assert browser.get("/api/status").json["jobs"] == []
    backend.gate.clear()
    note_id = services.import_files([Upload(write_tone(tmp_path / "a.flac"), "a.flac")])[0]["id"]
    wait_for(lambda: backend.analysed)
    assert browser.get("/api/status").json["jobs"] == [
        {"note_id": note_id, "kind": "transcription", "stage": "listen", "progress": 0.5}
    ]


def test_remember_refuses_an_old_voice_print(services: Services, browser: Browser) -> None:
    note_id = add_note(services)
    services.library.save_analysis(note_id, LESSON, encoder="older-voices")
    speaker_id = browser.get(f"/api/notes/{note_id}").json["speakers"][0]["id"]
    response = browser.post(f"/api/notes/{note_id}/speakers/{speaker_id}/remember", {"name": "Frau Post"})
    assert (response.status_code, response.json["error"]["code"]) == (409, "no_voice_print")
