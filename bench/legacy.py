from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

import numpy as np
from common import MODELS, SAMPLE_RATE, THREADS

BLOCK = SAMPLE_RATE // 10
CHUNK_SECONDS = 3.0
SPEECH_ENERGY = 0.005
SILENCE_SECONDS = 0.8
LIVE_PROMPT = "Dies ist eine Vorlesung oder Unterrichtsstunde auf Deutsch. "
FILTER_THRESHOLD = 0.30
PROFILE_CHUNKS = 5


@dataclass(frozen=True, slots=True)
class Chunk:
    start: float
    end: float
    audio: np.ndarray
    lost_at_stop: bool = False


def recorder_level(audio: np.ndarray) -> np.ndarray:
    audio = audio - np.mean(audio)
    peak = np.max(np.abs(audio), initial=0.0)
    return (audio / peak * 0.9 if peak > 0 else audio).astype(np.float32)


def recorder_chunks(audio: np.ndarray) -> Iterator[Chunk]:
    begin, silent, heard = 0, 0, False
    for position in range(0, len(audio), BLOCK):
        block = audio[position : position + BLOCK]
        end = position + len(block)
        if np.sqrt(np.mean(block**2)) > SPEECH_ENERGY:
            heard, silent = True, 0
        else:
            silent += len(block)
        seconds = (end - begin) / SAMPLE_RATE
        paused = silent / SAMPLE_RATE >= SILENCE_SECONDS and seconds >= 1.0
        if heard and (seconds >= CHUNK_SECONDS or paused):
            yield Chunk(begin / SAMPLE_RATE, end / SAMPLE_RATE, recorder_level(audio[begin:end]))
            begin, silent, heard = end, 0, False
    if begin < len(audio):
        yield Chunk(begin / SAMPLE_RATE, len(audio) / SAMPLE_RATE, recorder_level(audio[begin:]), True)


def load_whisper(name: str, gpu: bool):
    from faster_whisper import WhisperModel

    return WhisperModel(
        str(MODELS / f"whisper-{name}"),
        device="cuda" if gpu else "cpu",
        compute_type="int8",
        cpu_threads=THREADS,
    )


@dataclass(slots=True)
class LiveWhisper:
    model: object
    context: str = field(default="")

    def reset(self) -> None:
        self.context = ""

    def hear(self, audio: np.ndarray) -> str:
        peak = np.max(np.abs(audio), initial=0.0)
        if peak < 0.01:
            return ""
        audio = audio - np.mean(audio)
        audio = (audio / np.max(np.abs(audio)) * 0.95).astype(np.float32)
        segments, _ = self.model.transcribe(
            audio,
            language="de",
            task="transcribe",
            beam_size=5,
            best_of=5,
            patience=1.5,
            length_penalty=1.0,
            repetition_penalty=1.2,
            no_repeat_ngram_size=3,
            temperature=[0.0, 0.2, 0.4],
            compression_ratio_threshold=2.4,
            log_prob_threshold=-1.0,
            no_speech_threshold=0.6,
            condition_on_previous_text=True,
            initial_prompt=LIVE_PROMPT + self.context[-300:],
            vad_filter=True,
            vad_parameters={
                "threshold": 0.35,
                "min_speech_duration_ms": 200,
                "min_silence_duration_ms": 150,
                "speech_pad_ms": 100,
            },
            word_timestamps=False,
            without_timestamps=True,
        )
        text = " ".join(part for segment in segments if (part := segment.text.strip()))
        if text:
            self.context = f"{self.context} {text}"[-500:]
        return text


def file_transcription(model: object, audio: np.ndarray) -> str:
    segments, _ = model.transcribe(audio, language="de", beam_size=5, word_timestamps=False, vad_filter=True)
    return " ".join(segment.text.strip() for segment in segments)


@dataclass(frozen=True, slots=True)
class VoiceFilter:
    profile: np.ndarray

    @classmethod
    def enrol(cls, vectors: np.ndarray) -> VoiceFilter:
        return cls(vectors[-PROFILE_CHUNKS:])

    def similarity(self, vectors: np.ndarray) -> np.ndarray:
        scores = self.profile @ vectors.T
        return 0.7 * scores.max(axis=0) + 0.3 * scores.mean(axis=0)

    def accepts(self, vectors: np.ndarray) -> np.ndarray:
        return self.similarity(vectors) >= FILTER_THRESHOLD


def enrolment_chunks(audio: np.ndarray, seconds: float = 30.0) -> Sequence[np.ndarray]:
    length = int(CHUNK_SECONDS * SAMPLE_RATE)
    usable = int(seconds * SAMPLE_RATE)
    return [recorder_level(audio[start : start + length]) for start in range(0, usable - length + 1, length)]
