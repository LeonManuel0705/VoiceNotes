from __future__ import annotations

import logging
import queue
import threading
import time
from collections import deque
from collections.abc import Callable, Sequence
from enum import Enum, auto
from functools import partial
from pathlib import Path
from typing import Literal

import numpy as np

from .audio.files import RecordingWriter
from .audio.vad import Utterance, UtteranceSplitter, find_speech, loudness
from .audio.watch import AudioSource, MicrophoneWatch
from .awake import keep_awake
from .errors import VoiceNotesError
from .speakers.tracker import SpeakerTracker
from .speech.chunks import listen_alone
from .speech.invented import surely_spoken_language, without_invented
from .text.options import DEFAULT_OPTIONS, TextOptions
from .text.segments import build_segments
from .text.vocabulary import Vocabulary
from .types import SAMPLE_RATE, KnownVoice, Segment, SpeechEngine, Turn, VoiceEncoder, Word

log = logging.getLogger(__name__)

LEVEL_SECONDS = 0.1
QUIETEST_LEVEL = -60.0
LOUDEST_LEVEL = -10.0
DRAFT_EVERY = 1.2
DRAFT_REST = 7.0
SHORTEST_DRAFT = 0.8
MOST_WAITING = 300.0
PATIENCE = 3.0
REMEMBERED_WORDS = 300

State = Literal["ready", "recording", "paused", "stopped", "failed"]
OnEvent = Callable[[str, dict], None]


class Signal(Enum):
    PAUSE = auto()
    RESUME = auto()
    STOP = auto()


class LiveSession:
    def __init__(
        self,
        *,
        source: AudioSource,
        engine: SpeechEngine,
        encoder: VoiceEncoder | None,
        target: Path,
        on_event: OnEvent,
        voices: Sequence[KnownVoice] = (),
        vocabulary: Vocabulary | None = None,
        options: TextOptions = DEFAULT_OPTIONS,
        language: str | None = None,
        first_color: int = 0,
    ) -> None:
        self._engine = engine
        self._encoder = encoder
        self._target = target
        self._on_event = on_event
        self._vocabulary = vocabulary
        self._options = options
        self._language = language
        self._heard_language = language
        self._last_words: deque[Word] = deque(maxlen=REMEMBERED_WORDS)
        self._tracker = SpeakerTracker(encoder, voices, first_color) if encoder is not None else None

        self._state: State = "ready"
        self._writer: RecordingWriter | None = None
        self._inbox: queue.SimpleQueue[np.ndarray | Signal] = queue.SimpleQueue()
        self._microphone = MicrophoneWatch(
            source, self._receive, lambda notice: self._emit("recording.notice", notice)
        )
        self._unmeasured: list[np.ndarray] = []
        self._splitter = UtteranceSplitter()
        self._splitting = threading.Lock()
        self._detecting = True
        self._waiting: deque[Utterance] = deque()
        self._work = threading.Condition()
        self._heard_everything = False
        self._abandoned = False
        self._segments: list[Segment] = []
        self._segments_lock = threading.Lock()
        self._recorder = threading.Thread(target=self._record, name="voicenotes-recorder", daemon=True)
        self._listener = threading.Thread(target=self._listen, name="voicenotes-listener", daemon=True)

    @property
    def state(self) -> State:
        return self._state

    @property
    def elapsed(self) -> float:
        return self._writer.seconds if self._writer else 0.0

    @property
    def notice(self) -> dict | None:
        return self._microphone.notice

    @property
    def segments(self) -> list[dict]:
        with self._segments_lock:
            return [self._describe(key, segment) for key, segment in enumerate(self._segments)]

    def start(self) -> None:
        self._writer = RecordingWriter(self._target)
        self._state = "recording"
        try:
            self._microphone.start()
        except BaseException:
            self._state = "failed"
            self._writer.close()
            self._target.unlink(missing_ok=True)
            raise
        self._recorder.start()
        self._listener.start()

    def pause(self) -> None:
        if self._state == "recording":
            self._state = "paused"
            self._inbox.put(Signal.PAUSE)

    def resume(self) -> None:
        if self._state == "paused":
            self._state = "recording"
            self._inbox.put(Signal.RESUME)

    def stop(self) -> Path:
        self._end()
        self._listener.join(PATIENCE)
        self._abandon()
        return self._target

    def discard(self) -> None:
        self._abandon()
        self._end()
        self._target.unlink(missing_ok=True)

    def _end(self) -> None:
        if self._state in ("recording", "paused"):
            self._state = "stopped"
            try:
                self._microphone.stop()
            finally:
                self._inbox.put(Signal.STOP)
        self._recorder.join()

    def _abandon(self) -> None:
        with self._work:
            self._abandoned = True
            self._work.notify_all()

    def _receive(self, samples: np.ndarray) -> None:
        self._inbox.put(np.array(samples, dtype=np.float32))

    def _record(self) -> None:
        try:
            with keep_awake():
                self._take_in()
        except Exception as error:
            self._fail(error)
        finally:
            with self._work:
                self._heard_everything = True
                self._work.notify_all()

    def _take_in(self) -> None:
        try:
            self._follow_the_microphone()
        finally:
            self._split(UtteranceSplitter.flush)
            self._writer.close()

    def _follow_the_microphone(self) -> None:
        paused = False
        while True:
            try:
                item = self._inbox.get(timeout=LEVEL_SECONDS)
            except queue.Empty:
                samples = self._microphone.overdue()
            else:
                if item is Signal.STOP:
                    return
                if isinstance(item, Signal):
                    paused = item is Signal.PAUSE
                    self._split(UtteranceSplitter.flush)
                    continue
                samples = self._microphone.arrived(item)
            if samples.size and not paused:
                self._keep(samples)

    def _keep(self, samples: np.ndarray) -> None:
        self._writer.write(samples)
        self._split(lambda splitter: splitter.push(samples))
        self._unmeasured.append(samples)
        if sum(block.size for block in self._unmeasured) >= LEVEL_SECONDS * SAMPLE_RATE:
            self._report_level(np.concatenate(self._unmeasured))
            self._unmeasured.clear()

    def _split(self, step: Callable[[UtteranceSplitter], list[Utterance]]) -> None:
        if not self._detecting:
            return
        try:
            with self._splitting:
                finished = step(self._splitter)
        except Exception:
            log.exception("The speech detector failed, no more live text, the recording goes on")
            self._detecting = False
            with self._splitting:
                self._splitter = UtteranceSplitter()
            self._emit("recording.draft", {"start": round(self.elapsed, 3), "text": ""})
        else:
            self._hand_over(finished)

    def _report_level(self, samples: np.ndarray) -> None:
        decibels = float(loudness(samples).max())
        level = (decibels - QUIETEST_LEVEL) / (LOUDEST_LEVEL - QUIETEST_LEVEL)
        self._emit(
            "recording.level",
            {
                "level": round(min(max(level, 0.0), 1.0), 3),
                "elapsed": round(self.elapsed, 2),
                "speech": self._splitter.speaking,
            },
        )

    def _fail(self, error: Exception) -> None:
        log.error("The recording ended early", exc_info=error)
        if isinstance(error, VoiceNotesError):
            code, message = error.code, str(error)
        else:
            code, message = "failed", f"The recording ended early: {error}"
        self._state = "failed"
        try:
            self._microphone.stop()
        except Exception:
            log.exception("The microphone could not be closed")
        self._emit("recording.failed", {"message": message, "code": code})

    def _hand_over(self, utterances: Sequence[Utterance]) -> None:
        if not utterances:
            return
        with self._work:
            self._waiting.extend(utterances)
            while sum(utterance.seconds for utterance in self._waiting) > MOST_WAITING:
                late = self._waiting.popleft()
                log.warning("Live text is too slow, %.0f s are left to the final pass", late.seconds)
            self._work.notify_all()

    def _listen(self) -> None:
        try:
            self._engine.load()
            if self._encoder is not None:
                self._encoder.load()
        except Exception:
            log.exception("No live text, the recording goes on")
            return
        next_draft = 0.0
        shown = False
        while True:
            utterance = self._next_utterance(next_draft)
            if self._abandoned or (utterance is None and self._heard_everything):
                return
            started = time.monotonic()
            try:
                if utterance is not None:
                    self._write_down(utterance)
                    if shown:
                        self._emit("recording.draft", {"start": round(utterance.end, 3), "text": ""})
                    shown = False
                else:
                    shown = self._draft() or shown
            except Exception:
                log.exception("A sentence is missing in the live text, the recording goes on")
            finished = time.monotonic()
            next_draft = finished + max(DRAFT_EVERY - (finished - started), DRAFT_REST * (finished - started))

    def _next_utterance(self, next_draft: float) -> Utterance | None:
        with self._work:
            while not self._waiting and not self._heard_everything and not self._abandoned:
                remaining = next_draft - time.monotonic()
                if remaining <= 0 and self._draft_possible():
                    return None
                self._work.wait(max(remaining, LEVEL_SECONDS))
            return self._waiting.popleft() if self._waiting and not self._abandoned else None

    def _draft_possible(self) -> bool:
        with self._splitting:
            return self._splitter.running_seconds >= SHORTEST_DRAFT

    def _draft(self) -> bool:
        with self._splitting:
            running = self._splitter.running
        if running is None:
            return False
        words = self._hear(running)
        segments = self._compose(words, [])
        text = " ".join(segment.text for segment in segments)
        if not text or self._abandoned:
            return False
        self._emit("recording.draft", {"start": round(running.start, 3), "text": text})
        return True

    def _write_down(self, utterance: Utterance) -> None:
        words = self._hear(utterance)
        if not words:
            return
        self._last_words.extend(words)
        turns = self._turns(utterance)
        for segment in self._compose(words, turns):
            if self._abandoned:
                return
            with self._segments_lock:
                self._segments.append(segment)
                payload = self._describe(len(self._segments) - 1, segment)
            self._emit("recording.segment", payload)

    def _hear(self, utterance: Utterance) -> list[Word]:
        transcript = self._engine.transcribe(utterance.audio, self._language)
        usual = self._language or surely_spoken_language(self._last_words)
        self._heard_language = usual or transcript.language or self._heard_language
        words = without_invented(transcript.words, partial(self._hear_alone, utterance.audio), usual)
        return [
            Word(word.start + utterance.start, word.end + utterance.start, word.text, word.confidence)
            for word in words
        ]

    def _hear_alone(self, audio: np.ndarray, start: float, end: float) -> tuple[Word, ...]:
        return listen_alone(audio, start, end, lambda phrase: self._engine.transcribe(phrase).words)

    def _turns(self, utterance: Utterance) -> list[Turn]:
        if self._tracker is None:
            return []
        turns = self._tracker.follow(utterance.audio, find_speech(utterance.audio))
        return [
            Turn(turn.start + utterance.start, turn.end + utterance.start, turn.speaker) for turn in turns
        ]

    def _compose(self, words: Sequence[Word], turns: Sequence[Turn]) -> tuple[Segment, ...]:
        return build_segments(
            words, turns, language=self._heard_language, vocabulary=self._vocabulary, options=self._options
        )

    def _describe(self, key: int, segment: Segment) -> dict:
        known = self._tracker is not None and segment.speaker is not None
        return {
            "key": key,
            "start": round(segment.start, 3),
            "end": round(segment.end, 3),
            "text": segment.text,
            "speaker": self._tracker.speaker(segment.speaker) if known else None,
        }

    def _emit(self, name: str, payload: dict) -> None:
        try:
            self._on_event(name, payload)
        except Exception:
            log.exception("An event of the recording could not be delivered")
