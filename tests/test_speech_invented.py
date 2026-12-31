from __future__ import annotations

import numpy as np
import pytest

from voicenotes.audio.vad import FRAME
from voicenotes.speech.chunks import transcribe_chunks
from voicenotes.speech.invented import surely_spoken_language, without_invented
from voicenotes.types import SAMPLE_RATE, Word

GERMAN = "Wir haben das Thema gestern besprochen und ihr habt die Aufgabe."


def said(text: str, start: float = 0.0, confidence: float = 0.98) -> list[Word]:
    return [
        Word(start + index * 0.3, start + index * 0.3 + 0.25, word, confidence)
        for index, word in enumerate(text.split())
    ]


class Again:
    def __init__(self, answer: str = "") -> None:
        self.answer = answer
        self.asked: list[tuple[float, float]] = []

    def __call__(self, start: float, end: float) -> list[Word]:
        self.asked.append((round(start, 2), round(end, 2)))
        return said(self.answer)


def left(words: list[Word], again: Again, language: str | None = None) -> str:
    home = language or surely_spoken_language(words)
    return " ".join(word.text for word in without_invented(words, again, home))


def test_an_unsure_english_phrase_nobody_hears_twice_is_left_out():
    again = Again()
    words = [*said("Yeah, I think that's a good", confidence=0.3), *said(GERMAN, start=4)]
    assert left(words, again) == GERMAN
    assert again.asked == [(0.0, 1.75)]


def test_an_unsure_phrase_that_is_heard_again_stays():
    words = [*said(GERMAN), *said("I think that's a good idea.", start=6, confidence=0.3)]
    assert left(words, Again("think that's a good")).endswith("good idea.")


def test_clear_english_in_a_german_lesson_stays_without_a_second_listen():
    again = Again()
    words = [*said(GERMAN), *said("To be or not to be, that is the question.", start=6, confidence=0.9)]
    assert left(words, again).endswith("the question.")
    assert again.asked == []


def test_an_unsure_phrase_next_to_clear_english_stays():
    again = Again()
    words = [
        *said(GERMAN),
        *said("What did they say about the people?", start=6),
        *said("I think it was good.", start=12, confidence=0.3),
    ]
    assert left(words, again).endswith("think it was good.")
    assert again.asked == []


def test_clear_english_far_away_does_not_vouch_for_a_phrase():
    words = [
        *said("What did they say about the people?"),
        *said(f"{GERMAN} {GERMAN}", start=6),
        *said("I think it was good.", start=60, confidence=0.3),
    ]
    assert left(words, Again()).endswith("Aufgabe.")


def test_an_english_recording_is_never_touched():
    words = [*said("We talked about this and it was good."), *said("I think that is", 20, 0.2)]
    assert left(words, Again()).endswith("I think that is")
    assert left(said("I think that is", confidence=0.2), Again(), language="en") == "I think that is"


@pytest.mark.parametrize("language", [None, "sv"])
def test_without_a_language_that_is_known_nothing_is_left_out(language):
    again = Again()
    mumbled = said("I think that's a good idea and we should do it.", confidence=0.3)
    assert left(mumbled, again, language).endswith("should do it.")
    assert again.asked == []


def test_unsure_german_and_single_foreign_words_stay():
    mumbled = said("Und dann haben wir noch die Arbeitsblätter verteilt.", confidence=0.2)
    okay = said("Okay.", start=5, confidence=0.2)
    assert left([*mumbled, *okay], Again(), language="de").endswith("verteilt. Okay.")


def test_names_around_a_few_english_words_stay():
    words = [*said(GERMAN), *said("Präsidenten Kundalini with the Bishkek Tamasese", 6, 0.3)]
    assert left(words, Again()).endswith("Tamasese")


def test_german_next_to_an_invented_phrase_stays():
    words = [*said("Oh my god, it's just a little"), *said(GERMAN, start=2.45)]
    words = [Word(w.start, w.end, w.text, 0.3) if w.start < 2.4 else w for w in words]
    assert left(words, Again()) == GERMAN


def test_a_whole_recording_is_checked_with_the_phrase_alone():
    heard: list[float] = []

    def listen(samples: np.ndarray) -> tuple[Word, ...]:
        heard.append(samples.size / SAMPLE_RATE)
        if len(heard) > 1:
            return ()
        return tuple([*said("I think it's a good", start=1, confidence=0.3), *said(GERMAN, start=4)])

    transcript = transcribe_chunks(
        np.full(8 * SAMPLE_RATE, 0.2, dtype=np.float32),
        listen,
        engine="fake",
        language=None,
        progress=None,
        scorer=lambda samples: np.zeros(samples.size // FRAME, dtype=np.float32) + 0.2,
    )
    assert " ".join(word.text for word in transcript.words) == GERMAN
    assert transcript.language == "de"
    assert heard[1:] == [1.45 + 0.6 + 1.0]
