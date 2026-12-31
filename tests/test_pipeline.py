from __future__ import annotations

import numpy as np
import pytest

from voicenotes import pipeline
from voicenotes.errors import NoAudio, NoSpeech
from voicenotes.pipeline import analyse
from voicenotes.types import SAMPLE_RATE, KnownVoice, Region, Transcript, Word

LINES = [
    (0.0, "Heute geht es um Licht."),
    (4.0, "Woher kommt der Sauerstoff?"),
    (8.0, "Aus dem Wasser."),
    (12.0, "Danke."),
]
SPEAKERS = [0, 1, 0, 2]
REGIONS = tuple(Region(start, start + 3) for start, _ in LINES)


class Engine:
    name = label = "fake"

    def __init__(self, lines=LINES, regions=()) -> None:
        self.lines = lines
        self.regions = regions

    def transcribe(self, audio, language=None, progress=None) -> Transcript:
        progress(0.5)
        words = [
            Word(start + index * 0.4, start + index * 0.4 + 0.35, text)
            for start, line in self.lines
            for index, text in enumerate(line.split())
        ]
        return Transcript(tuple(words), language or "de", audio.size / SAMPLE_RATE, self.name, self.regions)


class Encoder:
    name = "fake"
    dimension = 3

    def embed(self, clips) -> np.ndarray:
        return np.eye(3, dtype=np.float32)[[int(np.median(clip) * 10) for clip in clips]]


@pytest.fixture
def room(monkeypatch) -> np.ndarray:
    audio = np.zeros(16 * SAMPLE_RATE, dtype=np.float32)
    for (start, _), who in zip(LINES, SPEAKERS, strict=True):
        audio[int(start * SAMPLE_RATE) : int((start + 3) * SAMPLE_RATE)] = who / 10 + 0.05
    monkeypatch.setattr(pipeline, "find_speech", lambda _: REGIONS)
    return audio


def test_everyone_gets_their_own_sentences(room):
    voices = [KnownVoice(8, "Ben", np.array([0, 1, 0], dtype=np.float32))]
    result = analyse(room, engine=Engine(), encoder=Encoder(), voices=voices)
    assert [(segment.speaker, segment.text) for segment in result.segments] == [
        (0, "Heute geht es um Licht."),
        (1, "Woher kommt der Sauerstoff?"),
        (0, "Aus dem Wasser."),
        (2, "Danke."),
    ]
    assert [speaker.voice_id for speaker in result.speakers] == [None, 8, None]
    assert (result.duration, result.language, result.engine) == (16.0, "de", "fake")


def test_speech_the_engine_has_found_is_not_searched_again(room, monkeypatch):
    expected = analyse(room, engine=Engine(), encoder=Encoder())
    monkeypatch.setattr(pipeline, "find_speech", None)
    result = analyse(room, engine=Engine(regions=REGIONS), encoder=Encoder())
    assert result.segments == expected.segments


def test_someone_who_never_says_a_word_is_not_listed(room):
    result = analyse(room, engine=Engine([LINES[0], LINES[3]]), encoder=Encoder())
    assert [segment.speaker for segment in result.segments] == [0, 1]
    assert [speaker.index for speaker in result.speakers] == [0, 1]
    assert result.speakers[1].embedding.argmax() == 2


def lesson(*answers: str, seconds: float = 3.0) -> tuple[np.ndarray, Engine]:
    lines = [(index * 3.0, "Das ist ein langer Satz.") for index in range(50)]
    lines += [(150.0 + index * 20, answer) for index, answer in enumerate(answers)]
    audio = np.zeros(200 * SAMPLE_RATE, dtype=np.float32)
    audio[: 150 * SAMPLE_RATE] = 0.05
    for index in range(len(answers)):
        begin = 150 + index * 20
        audio[begin * SAMPLE_RATE : int((begin + seconds) * SAMPLE_RATE)] = 0.15 + index / 10
    regions = [Region(0, 150), *(Region(150 + i * 20, 150 + i * 20 + seconds) for i in range(len(answers)))]
    return audio, Engine(lines, tuple(regions))


def test_one_short_sentence_in_a_long_lesson_is_a_person():
    audio, engine = lesson("Weil es warm ist.", "Drei ganze Wörter.")
    result = analyse(audio, engine=engine, encoder=Encoder())
    assert [speaker.index for speaker in result.speakers] == [0, 1, 2]
    assert [segment.speaker for segment in result.segments[-2:]] == [1, 2]


def test_a_word_or_two_in_a_long_lesson_belong_to_nobody():
    audio, engine = lesson("Na ja.", "Weil es warm ist.")
    result = analyse(audio, engine=engine, encoder=Encoder())
    assert len(result.speakers) == 2
    assert [(segment.speaker, segment.text) for segment in result.segments[-2:]] == [
        (None, "Na ja."),
        (1, "Weil es warm ist."),
    ]


def test_twelve_seconds_with_three_words_are_not_a_person():
    audio, engine = lesson("Sein Klang. Daraus.", seconds=12)
    result = analyse(audio, engine=engine, encoder=Encoder())
    assert [speaker.index for speaker in result.speakers] == [0]
    assert result.segments[-1].speaker is None


def test_a_saved_voice_is_named_for_a_single_word():
    audio, engine = lesson("Danke.")
    voices = [KnownVoice(8, "Ben", np.array([0, 1, 0], dtype=np.float32))]
    result = analyse(audio, engine=engine, encoder=Encoder(), voices=voices)
    assert result.speakers[1].voice_id == 8
    assert result.segments[-1].speaker == 1


def test_without_an_encoder_nobody_is_named(room):
    result = analyse(room, engine=Engine(), encoder=None)
    assert result.speakers == ()
    assert {segment.speaker for segment in result.segments} == {None}


def test_progress_runs_through_the_stages_in_order(room):
    seen = []
    analyse(room, engine=Engine(), encoder=Encoder(), progress=lambda *step: seen.append(step))
    stages = [stage for stage, _ in seen]
    assert list(dict.fromkeys(stages)) == ["listen", "speakers", "write"]
    for stage in ("listen", "speakers", "write"):
        values = [value for name, value in seen if name == stage]
        assert values == sorted(values)
        assert (values[0], values[-1]) == (0.0, 1.0)


def test_a_recording_without_words_or_sound_says_so(room):
    with pytest.raises(NoSpeech):
        analyse(room, engine=Engine([]), encoder=Encoder())
    with pytest.raises(NoAudio):
        analyse(np.empty(0, dtype=np.float32), engine=Engine(), encoder=None)
