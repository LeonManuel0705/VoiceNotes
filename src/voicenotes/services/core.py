from __future__ import annotations

import shutil
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ..config import Paths
from ..store import Conflict, Library, NotFound
from ..store.notes import IN_PROGRESS
from .backend import Backend
from .bus import EventBus
from .desk import Desk
from .listening import new_audio_path, spoken_language
from .recorder import Recorder
from .titles import file_suffix, file_title
from .waveform import waveform
from .worker import Job, Worker

IDLE_SECONDS = 300.0
HOUSEKEEPING_SECONDS = 3600.0
KEEP_DELETED = timedelta(days=30)
SHUTDOWN_SECONDS = 3.0


@dataclass(frozen=True, slots=True)
class Upload:
    path: Path
    name: str


class Services:
    def __init__(self, paths: Paths, backend: Backend, *, idle_seconds: float = IDLE_SECONDS) -> None:
        self.paths = paths.ensure()
        self.incoming = paths.home / "incoming"
        self.backend = backend
        self.library = Library(paths.database)
        self.bus = EventBus()
        self._desk = Desk(paths, self.library, backend, self.bus)
        self._worker = Worker(
            lambda job: self._desk.run(job, self._worker),
            on_idle=backend.release,
            idle_seconds=idle_seconds,
            on_housekeeping=self.purge,
            housekeeping_seconds=HOUSEKEEPING_SECONDS,
        )
        self.recorder = Recorder(paths, self.library, backend, self.bus, self._worker)

    def start(self) -> None:
        shutil.rmtree(self.incoming, ignore_errors=True)
        self.incoming.mkdir(exist_ok=True)
        self.purge()
        self._desk.resume_unfinished(self._worker)
        self._worker.start()

    def close(self) -> None:
        self.recorder.close(SHUTDOWN_SECONDS)
        self._worker.close(SHUTDOWN_SECONDS)
        unfinished = self._worker.current
        if unfinished is not None and unfinished.kind == "transcription":
            self.library.count_attempt(unfinished.note_id, -1)
        self.bus.close()
        self.library.close()

    def wait_until_done(self, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        self.recorder.wait_until_finished(timeout)
        return self._worker.wait_until_done(max(0.0, deadline - time.monotonic()))

    def import_files(
        self, uploads: Sequence[Upload], *, folder_id: int | None = None, language: str | None = None
    ) -> list[dict]:
        self.backend.require_speech()
        if folder_id is not None:
            self.library.folder(folder_id)
        spoken = spoken_language(language or self.library.settings()["speech_language"])
        notes = []
        for upload in uploads:
            target = new_audio_path(self.paths, file_suffix(upload.name))
            shutil.move(upload.path, target)
            try:
                note = self.library.create_note(
                    title=file_title(upload.name),
                    source="file",
                    status="processing",
                    folder_id=folder_id,
                    language=spoken,
                    audio_file=target.name,
                )
            except BaseException:
                target.unlink()
                raise
            self._worker.submit(Job("transcription", note["id"]))
            self.bus.publish("note.updated", note)
            notes.append(note)
        return notes

    def retranscribe(self, note_id: int, language: str | None = None, *, discard_edits: bool = False) -> dict:
        self.backend.require_speech()
        self._require_settled(note_id)
        self.audio_path(note_id)
        spoken = spoken_language(language or self.library.settings()["speech_language"])
        note = self.library.begin_again(note_id, language=spoken, discard_edits=discard_edits)
        self._worker.submit(Job("transcription", note_id))
        self.bus.publish("note.updated", note)
        return note

    def request_insights(self, note_id: int) -> None:
        self._require_settled(note_id)
        if not self.library.note(note_id)["segments"]:
            raise Conflict("This note has no text to summarise.", "no_text")
        self.backend.require_insights()
        job = Job("insights", note_id)
        if job not in self._worker.open_jobs():
            self._worker.submit(job)
            self.bus.publish("insights.progress", {"note_id": note_id, "progress": 0.0})

    def jobs(self) -> list[dict]:
        described = []
        for job in self._worker.open_jobs():
            stage, progress = self._desk.progress(job)
            described.append({"note_id": job.note_id, "kind": job.kind, "stage": stage, "progress": progress})
        return described

    def remember_speaker(self, note_id: int, speaker_id: int, name: str) -> dict:
        if self.library.voice_print_model(note_id, speaker_id) != self.backend.encoder_name:
            raise Conflict(
                "There is no current voice print for this speaker. Transcribe the note again first.",
                "no_voice_print",
            )
        voice = self.library.remember_speaker(note_id, speaker_id, name)
        self.note_changed(note_id)
        self.library_changed()
        return voice

    def download_model(self, model_id: str) -> dict:
        return self.backend.download(model_id, lambda model: self.bus.publish("model.progress", model))

    def update_note(self, note_id: int, changes: dict) -> dict:
        note = self.library.update_note(note_id, changes)
        self.bus.publish("note.updated", note)
        if "tags" in changes or "folder_id" in changes:
            self.library_changed()
        return note

    def delete_note(self, note_id: int) -> None:
        self._refuse_while_recorded(note_id)
        self.library.delete_note(note_id)
        self.bus.publish("note.deleted", {"note_id": note_id})
        self.library_changed()

    def restore_note(self, note_id: int) -> dict:
        note = self.library.restore_note(note_id)
        if note["status"] == "processing":
            self._worker.submit(Job("transcription", note_id))
        self.bus.publish("note.updated", note)
        self.library_changed()
        return note

    def note_changed(self, note_id: int) -> None:
        self.bus.publish("note.updated", self.library.note_summary(note_id))

    def library_changed(self) -> None:
        self.bus.publish("library.changed", {})

    def audio_path(self, note_id: int) -> Path:
        self.library.note(note_id)
        self._refuse_while_recorded(note_id)
        audio_file = self.library.audio_file(note_id)
        path = self.paths.recordings / (audio_file or "")
        if not audio_file or not path.is_file():
            raise NotFound("The audio of this note is not stored any more.", "no_audio")
        return path

    def peaks(self, note_id: int, count: int) -> list[float]:
        return waveform(self.audio_path(note_id), count)

    def purge(self) -> None:
        moment = datetime.now(UTC) - KEEP_DELETED
        outdated = self.library.deleted_before(moment)
        for note_id in outdated:
            self.library.purge_note(note_id, moment, self._remove_audio)
        if outdated:
            self.library.database.scrub()
        self.library.database.forget_copies(moment)

    def _remove_audio(self, audio_file: str) -> None:
        (self.paths.recordings / audio_file).unlink(missing_ok=True)

    def _refuse_while_recorded(self, note_id: int) -> None:
        if self.recorder.is_recording(note_id):
            raise Conflict("This note is being recorded right now.", "recording_active")

    def _require_settled(self, note_id: int) -> None:
        if self.library.note(note_id)["status"] in IN_PROGRESS:
            raise Conflict("This note is still being transcribed.", "note_busy")
