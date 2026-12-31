from __future__ import annotations

import logging
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

from ..config import Paths
from ..store import Conflict, Library
from ..store.transcript import first_color
from .backend import Backend, RecordingSession
from .bus import EventBus
from .listening import listening_options, new_audio_path, spoken_language
from .titles import recording_title
from .worker import Job, Worker

log = logging.getLogger(__name__)

BREAKS = ("disk_full", "microphone")


@dataclass(slots=True)
class ActiveRecording:
    note_id: int
    language: str | None
    session: RecordingSession = field(init=False)
    state: str = "recording"
    broke_off: str | None = None


class Recorder:
    def __init__(
        self, paths: Paths, library: Library, backend: Backend, bus: EventBus, worker: Worker
    ) -> None:
        self._paths = paths
        self._library = library
        self._backend = backend
        self._bus = bus
        self._worker = worker
        self._active: ActiveRecording | None = None
        self._lock = threading.RLock()
        self._finishing: list[threading.Thread] = []

    def current(self) -> dict | None:
        with self._lock:
            return self._describe(self._active) if self._active else None

    def is_recording(self, note_id: int) -> bool:
        with self._lock:
            return self._active is not None and self._active.note_id == note_id

    def start(
        self,
        *,
        folder_id: int | None = None,
        device: str | None = None,
        language: str | None = None,
        browser_language: str = "en",
    ) -> dict:
        with self._lock:
            if self._active is not None:
                raise Conflict("A recording is already running.", "recording_active")
            self._backend.require_speech()
            settings = self._library.settings()
            shown = settings["interface_language"]
            folder = self._library.folder(folder_id)["name"] if folder_id is not None else None
            spoken = spoken_language(language or settings["speech_language"])
            target = new_audio_path(self._paths, ".flac")
            note = self._library.create_note(
                title=recording_title(datetime.now(), browser_language if shown == "auto" else shown, folder),
                source="microphone",
                status="recording",
                folder_id=folder_id,
                language=spoken,
                audio_file=target.name,
            )
            try:
                active = ActiveRecording(note["id"], spoken)
                active.session = self._backend.open_session(
                    target=target,
                    device=device or settings["device"],
                    language=spoken,
                    first_color=first_color(note["id"]),
                    on_event=lambda name, payload: self._hear(active, name, payload),
                    **listening_options(self._library, self._backend),
                )
                self._active = active
                self._worker.hold()
                self._backend.recording_changed(True)
                active.session.start()
            except BaseException:
                self._active = None
                self._let_worker_continue()
                self._library.erase_note(note["id"])
                target.unlink(missing_ok=True)
                raise
            started = self._describe(active)
        self._bus.publish("recording.started", started)
        self._bus.publish("note.updated", note)
        return started

    def switch(self, state: str) -> dict:
        with self._lock:
            active = self._require()
            if active.state != state:
                if state == "paused":
                    active.session.pause()
                else:
                    active.session.resume()
                active.state = state
                name = "recording.paused" if state == "paused" else "recording.resumed"
                self._bus.publish(name, self._describe(active))
            return self._describe(active)

    def stop(self) -> dict:
        return self._wind_up(self._take())

    def discard(self) -> None:
        active = self._take()
        try:
            active.session.discard()
            self._library.erase_note(active.note_id)
        finally:
            self._let_worker_continue()
        self._bus.publish("note.deleted", {"note_id": active.note_id})

    def _describe(self, active: ActiveRecording) -> dict:
        return {
            "note_id": active.note_id,
            "state": active.state,
            "elapsed": round(active.session.elapsed, 2),
            "language": active.language,
            "folder_id": self._library.note_summary(active.note_id)["folder_id"],
            "notice": active.session.notice,
            "segments": active.session.segments,
        }

    def wait_until_finished(self, timeout: float) -> None:
        deadline = time.monotonic() + timeout
        for thread in list(self._finishing):
            thread.join(max(0.0, deadline - time.monotonic()))

    def close(self, timeout: float) -> None:
        with self._lock:
            active, self._active = self._active, None
        if active is not None:
            self._end(active)
            self._mark_as_processing(active)
            self._save_live_text(active)
        self.wait_until_finished(timeout)

    def _hear(self, active: ActiveRecording, name: str, payload: dict) -> None:
        if self._active is not active:
            return
        self._bus.publish(name, payload)
        if name == "recording.failed":
            active.broke_off = payload["code"] if payload["code"] in BREAKS else "failed"
            threading.Thread(target=self._stop_failed, args=(active,), daemon=True).start()

    def _stop_failed(self, active: ActiveRecording) -> None:
        with self._lock:
            if self._active is not active:
                return
            self._active = None
        self._wind_up(active)

    def _require(self) -> ActiveRecording:
        if self._active is None:
            raise Conflict("There is no recording right now.", "no_recording")
        return self._active

    def _take(self) -> ActiveRecording:
        with self._lock:
            active = self._require()
            self._active = None
            return active

    def _wind_up(self, active: ActiveRecording) -> dict:
        ending = threading.Thread(target=self._end, args=(active,), daemon=True)
        ending.start()
        try:
            note = self._mark_as_processing(active)
            self._bus.publish("recording.stopped", note)
            return note
        finally:
            rest = threading.Thread(target=self._finish_and_queue, args=(active, ending), daemon=True)
            self._finishing = [*(other for other in self._finishing if other.is_alive()), rest]
            rest.start()

    def _finish_and_queue(self, active: ActiveRecording, ending: threading.Thread) -> None:
        try:
            ending.join()
            self._save_live_text(active)
            self._worker.submit(Job("transcription", active.note_id), first=True)
            self._bus.publish("note.updated", self._library.note_summary(active.note_id))
        finally:
            self._let_worker_continue()

    def _end(self, active: ActiveRecording) -> None:
        try:
            active.session.stop()
        except Exception:
            log.exception("The recording did not end cleanly, its audio is still on disk")

    def _mark_as_processing(self, active: ActiveRecording) -> dict:
        columns = {"duration": round(active.session.elapsed, 3), "broke_off": active.broke_off}
        try:
            return self._library.set_status(active.note_id, "processing", **columns)
        except sqlite3.Error:
            log.exception("The library cannot be written, the recording is on disk and gets transcribed")
            return {**self._library.note_summary(active.note_id), "status": "processing", **columns}

    def _save_live_text(self, active: ActiveRecording) -> None:
        try:
            self._library.save_live_segments(active.note_id, active.session.segments)
        except sqlite3.Error:
            log.exception("The live text could not be saved, the transcription replaces it")

    def _let_worker_continue(self) -> None:
        with self._lock:
            if self._active is None:
                self._backend.recording_changed(False)
                self._worker.resume()
