from __future__ import annotations

import logging
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from ..audio.files import RecordingWriter, repair
from ..config import Paths
from ..errors import NoSpeech
from ..store import Library, NotFound
from ..store.notes import IN_PROGRESS
from .backend import Backend, Preempted
from .bus import EventBus
from .failures import describe
from .listening import listening_options, new_audio_path
from .playback import plays_in_browsers
from .waveform import signature_levels
from .worker import Job, Worker

log = logging.getLogger(__name__)

PROGRESS_INTERVAL = 0.1
MOST_ATTEMPTS = 2


class Desk:
    def __init__(self, paths: Paths, library: Library, backend: Backend, bus: EventBus) -> None:
        self._paths = paths
        self._library = library
        self._backend = backend
        self._bus = bus
        self._doing: tuple[Job | None, str | None, float] = (None, None, 0.0)

    def progress(self, job: Job) -> tuple[str | None, float]:
        doing, stage, progress = self._doing
        return (stage, progress) if doing == job else (None, 0.0)

    def resume_unfinished(self, worker: Worker) -> None:
        for note in self._library.unfinished_notes():
            note_id = note["id"]
            stored = note["audio_file"] and (self._paths.recordings / note["audio_file"]).is_file()
            if stored and note["attempts"] >= MOST_ATTEMPTS:
                self._library.fail_note(
                    note_id, "interrupted", "VoiceNotes stopped twice while working on this note."
                )
            elif stored:
                if note["status"] == "recording":
                    self._library.set_status(note_id, "processing")
                if note["deleted_at"] is None:
                    worker.submit(Job("transcription", note_id))
            else:
                self._library.fail_note(note_id, "no_audio", "The audio of this note is missing.")

    def run(self, job: Job, worker: Worker) -> None:
        try:
            note = self._library.note(job.note_id)
        except NotFound:
            return
        try:
            if job.kind == "insights":
                self._write_insights(job, note, worker)
            elif note["status"] in IN_PROGRESS:
                self._transcribe(job, note, worker)
        finally:
            self._doing = (None, None, 0.0)

    def _transcribe(self, job: Job, note: dict, worker: Worker) -> None:
        try:
            self._library.count_attempt(job.note_id)
            summary = self._analyse(job, note)
        except Exception as error:
            if worker.closing:
                self._library.count_attempt(job.note_id, -1)
                return
            code, message = describe(error, "The transcription failed")
            summary = self._failed(job.note_id, code, message)
        self._bus.publish("note.updated", summary)

    def _failed(self, note_id: int, code: str, message: str) -> dict:
        try:
            return self._library.fail_note(note_id, code, message)
        except sqlite3.Error:
            log.exception("The library cannot be written, the note is tried again after a restart")
            summary = self._library.note_summary(note_id)
            return {**summary, "status": "failed", "error": message, "error_code": code}

    def _analyse(self, job: Job, note: dict) -> dict:
        report = self._progress_reporter(job)
        report("decode", 0.0)
        audio_file = self._library.audio_file(job.note_id)
        path = self._paths.recordings / (audio_file or "")
        if not audio_file or not path.is_file():
            raise NotFound("The audio of this note is missing.", "no_audio")
        if note["source"] == "microphone" and not repair(path):
            raise NoSpeech("The recording contains no sound.")
        audio = self._backend.load_audio(path)
        analysis = self._backend.analyse(
            audio,
            note=note,
            language=self._library.requested_language(job.note_id),
            progress=report,
            **listening_options(self._library, self._backend),
        )
        if not analysis.segments:
            self._library.set_duration(job.note_id, analysis.duration)
            raise NoSpeech("Nobody speaks in this recording.")
        self._library.save_analysis(
            job.note_id, analysis, encoder=self._backend.encoder_name, levels=signature_levels(audio)
        )
        try:
            self._put_away(job.note_id, path, audio)
        except Exception:
            log.exception("The text is saved, but its audio stays as it was")
        return self._library.note_summary(job.note_id)

    def _put_away(self, note_id: int, path: Path, audio: np.ndarray) -> None:
        if not self._library.settings()["keep_audio"]:
            path.unlink(missing_ok=True)
            self._library.set_audio_file(note_id, None)
        elif not plays_in_browsers(path):
            self._make_playable(note_id, path, audio)

    def _make_playable(self, note_id: int, path: Path, audio: np.ndarray) -> None:
        playable = new_audio_path(self._paths, ".flac")
        try:
            writer = RecordingWriter(playable)
            writer.write(audio)
            writer.close()
            self._library.set_audio_file(note_id, playable.name)
        except BaseException:
            playable.unlink(missing_ok=True)
            raise
        path.unlink(missing_ok=True)

    def _progress_reporter(self, job: Job) -> Callable[[str, float], None]:
        last_stage, last_time = "", 0.0

        def report(stage: str, progress: float) -> None:
            nonlocal last_stage, last_time
            self._doing = (job, stage, round(progress, 3))
            now = time.monotonic()
            if stage == last_stage and progress < 1.0 and now - last_time < PROGRESS_INTERVAL:
                return
            last_stage, last_time = stage, now
            self._bus.publish(
                "note.progress", {"note_id": job.note_id, "stage": stage, "progress": round(progress, 3)}
            )

        return report

    def _write_insights(self, job: Job, note: dict, worker: Worker) -> None:
        def report(progress: float) -> None:
            self._doing = (job, None, round(progress, 3))
            self._bus.publish("insights.progress", {"note_id": job.note_id, "progress": round(progress, 3)})

        try:
            insights = self._library.save_insights(note, self._backend.summarise(note, report))
        except Preempted:
            worker.submit(job)
            return
        except Exception as error:
            if worker.closing:
                return
            code, message = describe(error, "The summary failed")
            self._bus.publish("insights.failed", {"note_id": job.note_id, "code": code, "message": message})
            return
        self._bus.publish("insights.ready", {"note_id": job.note_id, "insights": insights})
