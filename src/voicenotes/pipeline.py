from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

import numpy as np

from .audio.vad import find_speech
from .errors import NoAudio, NoSpeech
from .speakers.diarise import separate
from .text.options import DEFAULT_OPTIONS, TextOptions
from .text.segments import build_segments
from .text.vocabulary import Vocabulary
from .types import (
    SAMPLE_RATE,
    Analysis,
    DetectedSpeaker,
    KnownVoice,
    Progress,
    Segment,
    SpeechEngine,
    Turn,
    VoiceEncoder,
)

WORDS_THAT_LEAVE_SPLINTERS = 200
FEWEST_WORDS = 3
SECONDS_PER_WORD = 2.0
SURELY_A_PERSON = 10


def analyse(
    audio: np.ndarray,
    *,
    engine: SpeechEngine,
    encoder: VoiceEncoder | None,
    voices: Sequence[KnownVoice] = (),
    language: str | None = None,
    vocabulary: Vocabulary | None = None,
    options: TextOptions = DEFAULT_OPTIONS,
    progress: Progress | None = None,
) -> Analysis:
    if audio.size == 0:
        raise NoAudio("The recording contains no sound.")
    report = progress or (lambda stage, value: None)

    report("listen", 0.0)
    transcript = engine.transcribe(audio, language, lambda value: report("listen", value))
    report("listen", 1.0)
    if not transcript.words:
        raise NoSpeech("Nobody was heard speaking in this recording.")

    turns: list[Turn] = []
    speakers: list[DetectedSpeaker] = []
    if encoder is not None:
        report("speakers", 0.0)
        regions = transcript.regions or find_speech(audio)
        turns, speakers = separate(audio, regions, encoder, voices, lambda value: report("speakers", value))
        report("speakers", 1.0)

    report("write", 0.0)
    segments = build_segments(
        transcript.words, turns, language=transcript.language, vocabulary=vocabulary, options=options
    )
    segments, speakers = _only_people(segments, speakers)
    report("write", 1.0)
    return Analysis(
        duration=audio.size / SAMPLE_RATE,
        language=transcript.language,
        engine=transcript.engine,
        segments=segments,
        speakers=speakers,
    )


def _only_people(
    segments: Sequence[Segment], speakers: Sequence[DetectedSpeaker]
) -> tuple[tuple[Segment, ...], tuple[DetectedSpeaker, ...]]:
    words: Counter[int | None] = Counter()
    for segment in segments:
        words[segment.speaker] += len(segment.words)
    splinters_possible = max(words.values(), default=0) >= WORDS_THAT_LEAVE_SPLINTERS
    kept = [
        speaker
        for speaker in speakers
        if words[speaker.index] >= (_words_expected(speaker) if splinters_possible else 1)
    ]
    position = {speaker.index: index for index, speaker in enumerate(kept)}
    return (
        tuple(
            segment if segment.speaker is None else replace(segment, speaker=position.get(segment.speaker))
            for segment in segments
        ),
        tuple(replace(speaker, index=position[speaker.index]) for speaker in kept),
    )


def _words_expected(speaker: DetectedSpeaker) -> float:
    if speaker.voice_id is not None:
        return 1
    return min(max(speaker.seconds / SECONDS_PER_WORD, FEWEST_WORDS), SURELY_A_PERSON)
