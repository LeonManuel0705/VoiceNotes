from __future__ import annotations

import pytest

from voicenotes.speech.language import detect_language
from voicenotes.speech.words import Token, merge_tokens


def tokens(*texts: str, confidence: float = 0.9) -> list[Token]:
    return [Token(text, index * 0.1, index * 0.1 + 0.1, confidence) for index, text in enumerate(texts)]


def test_pieces_become_words_with_umlauts_and_marks():
    words = merge_tokens(tokens(" Gr", "ö", "ß", "ere", " Ü", "bungen", ",", " ja", "?"))
    assert [word.text for word in words] == ["Größere", "Übungen,", "ja?"]
    assert (words[0].start, words[0].end) == pytest.approx((0.0, 0.4))


def test_marks_do_not_stretch_a_word_or_lower_its_confidence():
    (word,) = merge_tokens([Token(" Haus", 1.0, 1.3, 0.95), Token(".", 2.4, 2.5, 0.2)])
    assert (word.text, word.end, word.confidence) == ("Haus.", 1.3, 0.95)


def test_a_mark_on_its_own_joins_the_word_before():
    words = merge_tokens(tokens(" gut", " ", ".", " Und"))
    assert [word.text for word in words] == ["gut.", "Und"]


def test_numbers_and_decimals_stay_in_one_piece():
    words = merge_tokens(tokens(" ", "1", "9", "4", "1", " 3", ",", "5"))
    assert [word.text for word in words] == ["1941", "3,5"]


def test_control_tokens_are_left_out():
    assert merge_tokens(tokens("<|de|>", "<unk>")) == ()
    assert [word.text for word in merge_tokens(tokens("<|nospeech|>", " Hallo"))] == ["Hallo"]


def test_a_word_is_as_uncertain_as_its_weakest_piece():
    (word,) = merge_tokens([Token(" Thyla", 0, 0.1, 0.9), Token("koid", 0.1, 0.2, 0.2)])
    assert word.confidence == 0.2


def test_every_word_has_a_length():
    (word,) = merge_tokens([Token(" a", 1.0, 1.0, 1.0)])
    assert word.end > word.start


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Heute sprechen wir über die Photosynthese und nicht über das Wetter.", "de"),
        ("Today we talk about the leaves and what they do with the light.", "en"),
        ("Aujourd'hui nous parlons de la lumière et des plantes dans le jardin.", "fr"),
        ("Er wurde dann in das Hospital in Cambridge verlegt.", "de"),
        ("Das schreiben wir morgen auf.", "de"),
        ("Hmm.", None),
        ("", None),
    ],
)
def test_the_language_is_named_only_when_it_is_clear(text, language):
    assert detect_language(text) == language
