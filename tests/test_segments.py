import random

import pytest

from voicenotes.text.options import TextOptions
from voicenotes.text.segments import LONGEST_LENGTH, assign_speakers, build_segments
from voicenotes.text.vocabulary import Vocabulary
from voicenotes.types import Turn, Word

KEEP = TextOptions(drop_hesitations=False)


def speak(text, start=0.0, seconds=0.3, gap=0.05):
    words = []
    for token in text.split():
        words.append(Word(round(start, 3), round(start + seconds, 3), token))
        start += seconds + gap
    return words


def texts(segments):
    return [segment.text for segment in segments]


def test_nothing_said_gives_no_segments():
    assert build_segments([], [Turn(0, 1, 0)]) == ()
    assert build_segments([Word(0, 1, " ")], []) == ()


def test_speaker_change_starts_a_segment():
    question, answer = speak("Was ist das?"), speak("Eine Zelle.", start=1.1)
    segments = build_segments([*question, *answer], [Turn(0, 1.05, 0), Turn(1.05, 2, 1)], language="de")
    assert [(segment.speaker, segment.text) for segment in segments] == [
        (0, "Was ist das?"),
        (1, "Eine Zelle."),
    ]
    assert (segments[1].start, segments[1].end) == (1.1, 1.75)


def test_word_between_turns_goes_to_the_nearer_one():
    words = [Word(0, 1, "eins"), Word(1.2, 1.4, "zwei"), Word(1.7, 1.9, "drei"), Word(2, 3, "vier")]
    assert assign_speakers(words, [Turn(0, 1, 4), Turn(2, 3, 7)]) == [4, 4, 7, 7]


def test_overlapping_turns_do_not_flicker():
    words = speak("wir reden hier alle durcheinander")
    assert assign_speakers(words, [Turn(0, 5, 0), Turn(0.5, 1.2, 1)]) == [0] * 5


def test_doubtful_single_word_joins_its_sentence():
    words = speak("Wir haben also heute viel vor.")
    segments = build_segments(words, [Turn(0, 0.69, 0), Turn(0.7, 1.0, 1), Turn(1.01, 3, 0)])
    assert [(segment.speaker, segment.text) for segment in segments] == [
        (0, "Wir haben also heute viel vor.")
    ]


def test_clear_single_word_answer_stays_alone():
    words = [
        *speak("Wie heißt die Hauptstadt?"),
        *speak("Berlin.", start=2.0),
        *speak("Sehr gut.", start=3.0),
    ]
    segments = build_segments(words, [Turn(0, 1.5, 0), Turn(1.9, 2.4, 1), Turn(2.9, 4, 0)])
    assert [(segment.speaker, segment.text) for segment in segments] == [
        (0, "Wie heißt die Hauptstadt?"),
        (1, "Berlin."),
        (0, "Sehr gut."),
    ]


@pytest.mark.parametrize("change", [0.95, 1.4])
def test_slightly_wrong_change_moves_to_the_sentence_end(change):
    words = speak("Das ist die Zelle. Und was macht sie?")
    segments = build_segments(words, [Turn(0, change, 0), Turn(change, 5, 1)])
    assert texts(segments) == ["Das ist die Zelle.", "Und was macht sie?"]


def test_short_reply_is_not_given_to_the_interrupted_speaker():
    words = speak("Und die Zelle hat Nein. Das stimmt so nicht.")
    segments = build_segments(words, [Turn(0, 1.38, 0), Turn(1.38, 5, 1)])
    assert texts(segments) == ["Und die Zelle hat", "Nein. Das stimmt so nicht."]


def test_long_pause_starts_a_segment_and_keeps_the_sentence_going():
    words = [*speak("Die Zelle besteht aus"), *speak("drei Teilen.", start=5)]
    assert texts(build_segments(words, [])) == ["Die Zelle besteht aus", "drei Teilen."]


def test_hesitation_does_not_look_like_a_pause():
    words = [*speak("Die Zelle ist"), Word(1.1, 3.0, "ähm"), *speak("rund.", start=3.1)]
    assert texts(build_segments(words, [], language="de")) == ["Die Zelle ist rund."]


def test_interrupted_speaker_continues_in_lower_case():
    words = [*speak("Das ist so,"), *speak("ja.", start=1.5), *speak("dass es geht.", start=2.5)]
    segments = build_segments(words, [Turn(0, 1.2, 0), Turn(1.4, 1.9, 1), Turn(2.4, 4, 0)])
    assert texts(segments) == ["Das ist so,", "Ja.", "dass es geht."]


def test_long_speech_is_cut_at_sentence_ends_only():
    sentence = "Am 3. Mai kam z. B. Dr. Müller mit Äpfeln, Birnen etc. zu uns in die Schule."
    segments = build_segments(speak(" ".join([sentence] * 12)), [Turn(0, 999, 0)], language="de")
    assert len(segments) > 2
    assert all(segment.text.endswith("Schule.") for segment in segments)
    assert all(150 < len(segment.text) <= LONGEST_LENGTH for segment in segments)


def test_speech_without_punctuation_is_cut_at_pauses():
    words = []
    for _ in range(12):
        words += speak("wort " * 40, start=words[-1].end + 0.6 if words else 0.0)
    segments = build_segments(words, [], options=KEEP)
    assert all(len(segment.text) <= LONGEST_LENGTH for segment in segments)
    assert sum(len(segment.words) for segment in segments) == 480
    starts = {word.start for index, word in enumerate(words) if index % 40 == 0}
    assert all(segment.start in starts for segment in segments)


def test_vocabulary_works_across_words_but_not_across_speakers():
    vocabulary = Vocabulary([("crisp er", "CRISPR")])
    words = speak("Das ist crisp er gut. Was ist crisp er? Ja.")
    segments = build_segments(words, [Turn(0, 99, 0)], vocabulary=vocabulary)
    assert texts(segments) == ["Das ist CRISPR gut. Was ist CRISPR? Ja."]
    assert segments[0].words[2] == Word(0.7, 1.35, "CRISPR")
    split = [*speak("Das ist crisp"), *speak("er kommt.", start=2)]
    segments = build_segments(split, [Turn(0, 1.1, 0), Turn(1.9, 3, 1)], vocabulary=vocabulary)
    assert texts(segments) == ["Das ist crisp", "Er kommt."]


def random_speech(chance):
    tokens = "ja nein. Zelle Zelle, z. B. 3. Mai und Und Das? äh hm gut! etc. Dr. ... Mitochondrium"
    words, turns = [], []
    moment = chance.random()
    for _ in range(chance.randint(1, 120)):
        length = chance.choice([0.0, 0.1, 0.3, 0.6])
        words.append(Word(moment, moment + length, chance.choice(tokens.split()), chance.random()))
        moment += length + chance.choice([0, 0, 0.02, 0.1, 0.4, 1.2, 3.0])
    position = chance.random() * 3
    for _ in range(chance.randint(0, 25)):
        length = chance.choice([0.2, 0.8, 3.0, 9.0])
        turns.append(Turn(position, position + length, chance.randint(0, 3)))
        position += length + chance.choice([-0.4, 0, 0, 0.3, 2.0])
    return words, turns


def test_no_word_is_lost_doubled_or_moved():
    chance = random.Random(11)
    for _ in range(1500):
        words, turns = random_speech(chance)
        segments = build_segments(words, turns, language="de", options=KEEP)
        found = [word for segment in segments for word in segment.words]
        assert [word.text.casefold() for word in found] == [word.text.casefold() for word in words]
        assert [(word.start, word.end) for word in found] == [(word.start, word.end) for word in words]
        for segment in segments:
            assert segment.text == " ".join(word.text for word in segment.words)
            assert (segment.start, segment.end) == (segment.words[0].start, segment.words[-1].end)
            assert (segment.speaker is None) == (not turns)
            assert 0 <= segment.confidence <= 1


def test_a_lecture_is_segmented_quickly():
    words = speak("Das ist ein ganz normaler Satz aus einer Stunde. " * 1500)
    turns = [Turn(index * 4.0, index * 4.0 + 4, index % 3) for index in range(1200)]
    assert sum(len(segment.words) for segment in build_segments(words, turns)) == 13500
