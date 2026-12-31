from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from contextlib import suppress
from pathlib import Path

import numpy as np

from ..audio.capture import Microphone, list_devices
from ..audio.decode import load_audio
from ..insights import create_language_model, summarise
from ..live import LiveSession
from ..models import (
    PARAKEET_MLX,
    PARAKEET_ONNX,
    VOICE_ENCODER,
    ModelDownloadError,
    ModelSpec,
    ModelStore,
    catalogue,
    is_apple_silicon,
)
from ..pipeline import analyse
from ..speakers.encoder import create_encoder
from ..speech.registry import create_engine
from ..store import Conflict, NotFound
from ..text.options import TextOptions
from ..text.vocabulary import Vocabulary
from ..types import Analysis, KnownVoice, LanguageModel, Progress, SpeechEngine, Transcript, VoiceEncoder
from .backend import OnEvent, Preempted


class LocalBackend:
    demo = False
    encoder_name = VOICE_ENCODER.id

    def __init__(self, models_folder: Path) -> None:
        self.store = ModelStore(models_folder)
        self._speech_spec = PARAKEET_MLX if is_apple_silicon() else PARAKEET_ONNX
        self._loading = threading.Lock()
        self._engine: SpeechEngine | None = None
        self._encoder: VoiceEncoder | None = None
        self._recording = False
        self._room_for_speech = threading.Event()
        self._room_for_speech.set()

    def engine(self) -> dict:
        return {"name": self._speech_spec.id, "label": self._speech_spec.label}

    def models(self) -> list[dict]:
        return [self._describe(spec) for spec in catalogue()]

    def download(self, model_id: str, on_change: Callable[[dict], None]) -> dict:
        spec = next((spec for spec in catalogue() if spec.id == model_id), None)
        if spec is None:
            raise NotFound(f"There is no model called {model_id}.")
        current = self._describe(spec)
        if current["state"] in ("ready", "downloading"):
            return current
        threading.Thread(
            target=self._download, args=(spec, on_change), name="voicenotes-download", daemon=True
        ).start()
        return current | {"state": "downloading", "progress": 0.0, "error": None}

    def devices(self) -> list[dict]:
        return list_devices()

    def require_speech(self) -> None:
        self._require(self._speech_spec)

    def require_insights(self) -> None:
        spec = next((spec for spec in catalogue() if spec.role == "insights"), None)
        if spec is None:
            raise Conflict("Summaries are not available on this computer.", "insights_unavailable")
        self._require(spec)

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
    ) -> LiveSession:
        engine, encoder = self._speech_models()
        return LiveSession(
            source=Microphone(device),
            engine=PatientEngine(engine, self._room_for_speech),
            encoder=encoder,
            voices=voices,
            vocabulary=Vocabulary(vocabulary),
            options=TextOptions(drop_hesitations=drop_hesitations),
            target=target,
            on_event=on_event,
            language=language,
            first_color=first_color,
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
        engine, encoder = self._speech_models()
        return analyse(
            audio,
            engine=engine,
            encoder=encoder,
            voices=voices,
            language=language,
            vocabulary=Vocabulary(vocabulary),
            options=TextOptions(drop_hesitations=drop_hesitations),
            progress=progress,
        )

    def summarise(self, note: dict, on_progress: Callable[[float], None]) -> dict:
        self._room_for_speech.clear()
        try:
            self.release()
            model = PreemptibleModel(create_language_model(self.store), self._refuse_while_recording)
            try:
                return summarise(model, note, on_progress)
            finally:
                model.unload()
        finally:
            self._room_for_speech.set()

    def recording_changed(self, active: bool) -> None:
        self._recording = active

    def release(self) -> None:
        with self._loading:
            for model in (self._engine, self._encoder):
                if model is not None:
                    model.unload()

    def _speech_models(self) -> tuple[SpeechEngine, VoiceEncoder | None]:
        with self._loading:
            if self._engine is None:
                self._engine = create_engine(self.store)
            if self._encoder is None and self.store.is_ready(VOICE_ENCODER):
                self._encoder = create_encoder(self.store)
            return self._engine, self._encoder

    def _refuse_while_recording(self) -> None:
        if self._recording:
            raise Preempted

    def _require(self, spec: ModelSpec) -> None:
        if not self.store.is_ready(spec):
            raise Conflict(f"{spec.label} is not downloaded yet ({spec.size_mb} MB).", "models_missing")

    def _describe(self, spec: ModelSpec) -> dict:
        current = self.store.state(spec)
        return {
            "id": spec.id,
            "label": spec.label,
            "role": spec.role,
            "size_mb": spec.size_mb,
            "required": spec.required,
            "state": current.state,
            "progress": round(current.progress, 4),
            "error": current.error,
            "error_code": ModelDownloadError.code if current.state == "error" else None,
        }

    def _download(self, spec: ModelSpec, on_change: Callable[[dict], None]) -> None:
        with suppress(ModelDownloadError):
            self.store.download(spec, lambda _progress: on_change(self._describe(spec)))
        on_change(self._describe(spec))


class PatientEngine:
    def __init__(self, engine: SpeechEngine, room: threading.Event) -> None:
        self.name = engine.name
        self.label = engine.label
        self._engine = engine
        self._room = room

    def load(self) -> None:
        self._room.wait()
        self._engine.load()

    def transcribe(
        self, audio: np.ndarray, language: str | None = None, progress: Callable[[float], None] | None = None
    ) -> Transcript:
        self._room.wait()
        return self._engine.transcribe(audio, language, progress)

    def unload(self) -> None:
        return None


class PreemptibleModel:
    def __init__(self, model: LanguageModel, check: Callable[[], None]) -> None:
        self.name = model.name
        self._model = model
        self._check = check

    def load(self) -> None:
        self._check()
        self._model.load()

    def generate(self, system: str, user: str, max_tokens: int) -> str:
        self._check()
        return self._model.generate(system, user, max_tokens)

    def unload(self) -> None:
        self._model.unload()
