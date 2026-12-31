from __future__ import annotations

import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

from ..audio.decode import load_audio
from ..services.backend import OnEvent
from ..store import NotFound
from ..store.shapes import spread
from ..types import SAMPLE_RATE, Analysis, DetectedSpeaker, KnownVoice, Progress, Segment, Word
from .lessons import IMPORTED, LIVE, SEEDED, Lesson
from .script import (
    ENCODER_NAME,
    ENGINE_NAME,
    INSIGHT_MODEL,
    analyse_lesson,
    insights_of,
    lesson_length,
    perform,
    voice_print,
)
from .session import DemoSession, Trouble

STAGES = (("decode", 0.4), ("listen", 2.2), ("speakers", 1.0), ("write", 0.4))
INSIGHT_SECONDS = 4.0
DOWNLOAD_SECONDS = 8.0
STEP_SECONDS = 0.05
MICROPHONE = "Demo microphone"
MODELS = (
    ("demo-speech", "Parakeet v3", "speech", 2509, True, "ready"),
    ("demo-voices", "ReDimNet2 B3", "voices", 17, True, "ready"),
    ("demo-insights", INSIGHT_MODEL, "insights", 2279, False, "ready"),
    ("demo-whisper", "Whisper large v3 turbo", "speech", 1622, False, "missing"),
)


class DemoBackend:
    demo = True
    encoder_name = ENCODER_NAME

    def __init__(self, pace: float = 1.0, trouble: Trouble | None = None) -> None:
        self._pace = pace
        self._trouble = trouble
        self._lock = threading.Lock()
        self._models = {
            model_id: {
                "id": model_id,
                "label": label,
                "role": role,
                "size_mb": size,
                "required": required,
                "state": state,
                "progress": 1.0 if state == "ready" else 0.0,
                "error": None,
                "error_code": None,
            }
            for model_id, label, role, size, required, state in MODELS
        }

    def engine(self) -> dict:
        return {"name": ENGINE_NAME, "label": "Parakeet v3"}

    def models(self) -> list[dict]:
        with self._lock:
            return [dict(model) for model in self._models.values()]

    def download(self, model_id: str, on_change: Callable[[dict], None]) -> dict:
        with self._lock:
            model = self._models.get(model_id)
            if model is None:
                raise NotFound(f"There is no model called {model_id}.")
            if model["state"] in ("ready", "downloading"):
                return dict(model)
            model |= {"state": "downloading", "progress": 0.0}
            started = dict(model)
        threading.Thread(target=self._pretend_download, args=(model_id, on_change), daemon=True).start()
        return started

    def devices(self) -> list[dict]:
        return [
            {"name": MICROPHONE, "default": True},
            {"name": "Demo conference table", "default": False},
        ]

    def require_speech(self) -> None:
        return None

    def require_insights(self) -> None:
        return None

    def open_session(
        self,
        *,
        target: Path,
        device: str | None,
        language: str | None,
        voices: Sequence[KnownVoice],
        vocabulary: Sequence[tuple[str, str]],
        drop_hesitations: bool,
        first_color: int,
        on_event: OnEvent,
    ) -> DemoSession:
        return DemoSession(
            target=target,
            voices=voices,
            first_color=first_color,
            on_event=on_event,
            device=device or MICROPHONE,
            trouble=self._trouble,
            pace=self._pace,
        )

    def load_audio(self, path: Path) -> np.ndarray:
        return load_audio(path)

    def analyse(
        self,
        audio: np.ndarray,
        *,
        note: dict,
        language: str | None,
        voices: Sequence[KnownVoice],
        vocabulary: Sequence[tuple[str, str]],
        drop_hesitations: bool,
        progress: Progress,
    ) -> Analysis:
        for stage, seconds in STAGES:
            self._wait(seconds, lambda done, stage=stage: progress(stage, done))
        duration = len(audio) / SAMPLE_RATE
        if note["segments"]:
            return repeat_analysis(note, duration)
        lesson = LIVE if note["source"] == "microphone" else IMPORTED
        known = {voice.name: voice.id for voice in voices}
        return analyse_lesson(lesson, known, stretch=duration / lesson_length(perform(lesson)))

    def summarise(self, note: dict, on_progress: Callable[[float], None]) -> dict:
        self._wait(INSIGHT_SECONDS, on_progress)
        return insights_of(find_lesson(note), note["segments"])

    def recording_changed(self, active: bool) -> None:
        return None

    def release(self) -> None:
        return None

    def _wait(self, seconds: float, report: Callable[[float], None]) -> None:
        steps = max(1, round(seconds / STEP_SECONDS))
        for step in range(steps + 1):
            report(step / steps)
            time.sleep(STEP_SECONDS * self._pace)

    def _pretend_download(self, model_id: str, on_change: Callable[[dict], None]) -> None:
        def report(done: float) -> None:
            with self._lock:
                model = self._models[model_id]
                model |= {"state": "ready" if done >= 1 else "downloading", "progress": round(done, 3)}
                current = dict(model)
            on_change(current)

        self._wait(DOWNLOAD_SECONDS, report)


def find_lesson(note: dict) -> Lesson:
    opening = note["segments"][0]["original"]
    lessons = (*SEEDED, LIVE, IMPORTED)
    return next(
        (lesson for lesson in lessons if lesson.turns and lesson.turns[0][1].startswith(opening)), LIVE
    )


def recognised_words(segment: dict) -> list:
    if segment["words"] and " ".join(text for _, _, text in segment["words"]) == segment["original"]:
        return segment["words"]
    return spread(segment["original"].split(), segment["start"], segment["end"])


def repeat_analysis(note: dict, duration: float) -> Analysis:
    index_of = {speaker["id"]: index for index, speaker in enumerate(note["speakers"])}
    segments = tuple(
        Segment(
            start=segment["start"],
            end=segment["end"],
            text=segment["original"],
            speaker=index_of.get(segment["speaker_id"]),
            words=tuple(Word(*word) for word in recognised_words(segment)),
            confidence=segment["confidence"],
        )
        for segment in note["segments"]
    )
    speakers = tuple(
        DetectedSpeaker(
            index=index_of[speaker["id"]],
            seconds=speaker["seconds"],
            embedding=voice_print(speaker["label"] or f"{note['id']}/{speaker['position']}"),
            voice_id=speaker["voice_id"],
            similarity=0.9 if speaker["voice_id"] else 0.0,
        )
        for speaker in note["speakers"]
    )
    return Analysis(duration, note["language"] or "de", ENGINE_NAME, segments, speakers)
