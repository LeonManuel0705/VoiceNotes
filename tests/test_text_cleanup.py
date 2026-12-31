import random

import pytest

from voicenotes.text.cleanup import clean, tidy
from voicenotes.text.options import TextOptions
from voicenotes.types import Word

UNCHANGED_GERMAN = [
    "Öffnet bitte die Datei und klickt auf Speichern.",
    "Das ist gleich eins, zwei oder drei Prozent.",
    "Das ist halt so, und eben deshalb sozusagen quasi egal.",
    "Ich meine, das das Haus betrifft, ist ist klar.",
    "Um acht Uhr geht es um die Wurst, um genau zu sein.",
    "Der Wert liegt bei 3,5 oder 3.5, also um 7:45 Uhr am 3.5.2026.",
    "Er kam am 3. Mai. Und dann ging er.",
    "Z. B. Dr. Müller, d. h. der Arzt, u. a. im 19. Jahrhundert.",
    "„Kommst du?“ fragte er, und sie sagte: „Ja!“",
    "Schüler:innen und/oder Lehrer*innen zahlen 5 % oder 5€.",
    "Siehe https://example.org/a,b;c?d=e!f und www.example.org/x, bitte.",
    "Schreib an leon.test@example.org oder öffne main.py.",
    "Ich weiß nicht ... vielleicht … doch... mal sehen.",
    "mRNA wird abgelesen. pH-Wert und iPhone bleiben klein.",
    "Es steht 3 : 2 für uns.",
    "Hm. Ja. Mhm, stimmt.",
    "Hm, das ist eine gute Frage.",
    "Der Berg ist 800 hm hoch.",
    "x ist gleich fünf minus zwei plus sieben.",
    "Das Eh, das Öhr und das Ähnliche bleiben, eh klar.",
    "Er sagte »Guten Tag« und ging.",
]

UNCHANGED_ENGLISH = [
    "I actually like it, you know, basically like that.",
    "One plus one equals two, literally.",
    "The the repeated word stays, and and so does this.",
    "Mr. Smith, e.g. at 7:45 p.m., paid $3.50 for it.",
    "He said “hello” and left.",
    "The UM campus is hummed about by umpires.",
    "No. That is wrong.",
]


@pytest.mark.parametrize("sentence", UNCHANGED_GERMAN)
def test_german_sentences_pass_through(sentence):
    assert clean(sentence, "de") == sentence


@pytest.mark.parametrize("sentence", UNCHANGED_ENGLISH)
def test_english_sentences_pass_through(sentence):
    assert clean(sentence, "en") == sentence


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Das ist gut , aber teuer .", "Das ist gut, aber teuer."),
        ("Das  ist\u00a0gut,aber teuer!Oder?", "Das ist gut, aber teuer! Oder?"),
        ("Ja ,aber", "Ja, aber"),
        ("Er sagte „ Hallo “ . Dann ( leise ) mehr .", "Er sagte „Hallo“. Dann (leise) mehr."),
        ('Sie rief " Halt " und ging.', 'Sie rief "Halt" und ging.'),
        ("Schau auf www.example.org,dann weiter.", "Schau auf www.example.org, dann weiter."),
        ("das ist gut. und dann? weiter! so", "Das ist gut. Und dann? Weiter! So"),
        ("das ist z. B. gut, am 3. tag etc. und so", "Das ist z. B. gut, am 3. tag etc. und so"),
        ("„das ist gut“, sagte er", "„Das ist gut“, sagte er"),
    ],
)
def test_spacing_and_capitals(raw, expected):
    assert clean(raw, "de") == expected


@pytest.mark.parametrize(
    ("raw", "language", "expected"),
    [
        ("Ähm, das ist äh die Zelle.", "de", "Das ist die Zelle."),
        ("Das ist die Zelle, ähm.", "de", "Das ist die Zelle."),
        ("Und das ist öhm?", "de", "Und das ist?"),
        ("Das ist hm schwierig.", "de", "Das ist schwierig."),
        ("Um, so we uh start erm now.", "en", "So we start now."),
        ("Ähm.", "de", ""),
    ],
)
def test_hesitations(raw, language, expected):
    assert clean(raw, language) == expected


@pytest.mark.parametrize("language", ["de", "en", None])
@pytest.mark.parametrize(
    "sentence",
    [
        "Es geht hier um Macht.",
        "Um neun Uhr schreiben wir das auf.",
        "Kümmert euch um die Vokabeln.",
        "Um den See",
        "Rund um London.",
        "Blättert um, Seite zwölf.",
        "Dreht euch bitte um.",
        "Er fragt, um, wie gesagt, Zeit zu gewinnen.",
        "Um The Great Gatsby zu verstehen, lest ihr Kapitel drei.",
        "Und worum geht es? Um Of Mice and Men.",
        "He said that es geht um Macht and then he left.",
        "Die Um- und Ausbauten, um the wall herum.",
    ],
)
def test_german_um_is_kept_whatever_the_recording_is_called(sentence, language):
    assert clean(sentence, language) == sentence


@pytest.mark.parametrize("language", ["de", "en", None])
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Um, I think he is afraid.", "I think he is afraid."),
        ("So, um, the witches meet him.", "So, the witches meet him."),
        ("And then he um kills the king.", "And then he kills the king."),
        ("Because of the, uh, prophecy.", "Because of the, prophecy."),
        ("He wants to be king, um.", "He wants to be king."),
        ("Worum geht es? Um, it is about power.", "Worum geht es? It is about power."),
        ("Um, it is about power. Um Macht geht es.", "It is about power. Um Macht geht es."),
    ],
)
def test_english_um_is_dropped_whatever_the_recording_is_called(raw, expected, language):
    assert clean(raw, language) == expected


@pytest.mark.parametrize(
    ("raw", "language", "expected"),
    [
        ("Um, Lady Macbeth.", "en", "Lady Macbeth."),
        ("Um, Lady Macbeth.", "de", "Um, Lady Macbeth."),
        ("Macbeth um Banquo", "en", "Macbeth um Banquo"),
        ("Macbeth uh Banquo", "en", "Macbeth Banquo"),
    ],
)
def test_the_recording_decides_only_where_the_sentence_says_nothing(raw, language, expected):
    assert clean(raw, language) == expected


def test_hesitations_can_be_kept():
    assert clean("ähm das ist äh so", "de", TextOptions(drop_hesitations=False)) == "Ähm das ist äh so"


def test_times_follow_the_words():
    words = [Word(0.0, 0.4, "gut,aber"), Word(0.4, 0.5, "ähm"), Word(0.5, 0.9, "teuer"), Word(0.9, 1.0, ".")]
    result = tidy(words, "de")
    assert [word.text for word in result] == ["Gut,", "aber", "teuer."]
    assert (result[0].start, result[1].end) == (0.0, 0.4)
    assert (result[2].start, result[2].end) == (0.5, 0.9)


PIECES = """
das ist gut Haus mRNA um äh ähm, ähm. hm hm. hmm, uh um, z. B. 3. Mai am und Und Das gut, gut. gut! gut?
ja,aber , . ! ? ... … „ “ " ( ) » « „gut“ (gut) "gut" 3 5 : 3,5 7:45 https://a.de/b,c www.a.de,b etc. usw.
Dr. III. a. i - – 's ’ ”, “. ,aber x , , .. ?! a,bc the, he is um, uh, So, geht um. um, So. about
"""


def random_text(chance):
    return " ".join(chance.choices(PIECES.split(), k=chance.randint(1, 12)))


@pytest.mark.parametrize("language", ["de", "en", None])
def test_cleaning_twice_changes_nothing(language):
    chance = random.Random(7)
    for _ in range(2000):
        raw = random_text(chance)
        once = clean(raw, language)
        assert clean(once, language) == once, raw


def test_only_known_changes_happen():
    chance = random.Random(8)
    for _ in range(3000):
        raw = random_text(chance)
        kept = clean(raw, "de", TextOptions(drop_hesitations=False))
        letters = [character for character in raw.casefold() if character.isalnum()]
        assert [character for character in kept.casefold() if character.isalnum()] == letters, raw
