import random
import re

import pytest

from voicenotes.text.vocabulary import Vocabulary
from voicenotes.types import Word


def words(text):
    return [Word(float(index), index + 0.5, token, 0.8) for index, token in enumerate(text.split())]


@pytest.mark.parametrize(
    ("entries", "text", "expected"),
    [
        ([("crisp er", "CRISPR")], "Mit Crisp er, sagt er.", "Mit CRISPR, sagt er."),
        (
            [("crisp er", "CRISPR")],
            "Die Crisp-er-Methode und crisp, er.",
            "Die CRISPR-Methode und crisp, er.",
        ),
        ([("crisper", "CRISPR")], "Knuspercrisper crisperig Crisper", "Knuspercrisper crisperig CRISPR"),
        ([("er", "ER")], "Der Lehrer hat er gesagt", "Der Lehrer hat ER gesagt"),
        ([("a b", "X"), ("a b c", "Y")], "a b c a b", "Y X"),
        ([("a", "b"), ("b", "a")], "a b a", "b a b"),
        ([("a", "b"), ("b", "c")], "a b", "b c"),
        ([("Müller", "Frau Müller")], "Müller und Frau Müller", "Frau Müller und Frau Müller"),
        ([("node js", "Node.js")], "Wir nutzen node js.", "Wir nutzen Node.js."),
        ([("crisper", "CRISPR")], "Siehe www.crisper.de und crisper.", "Siehe www.crisper.de und CRISPR."),
        ([("c plus plus", "C++")], "In c plus plus geht das.", "In C++ geht das."),
        ([("größe", "Größe")], "die GRÖSSE und die größe", "die GRÖSSE und die Größe"),
        ([("ph wert", "pH-Wert")], "Der ph-Wert\nsteigt", "Der pH-Wert\nsteigt"),
        ([("", "x"), ("y", " ")], "x y", "x y"),
        ([], "bleibt so", "bleibt so"),
        ([(r"a\d", r"\1")], r"das a\d hier", r"das \1 hier"),
    ],
)
def test_apply(entries, text, expected):
    assert Vocabulary(entries).apply(text) == expected


@pytest.mark.parametrize(
    ("entry", "text", "expected"),
    [
        (("Krisper", "CRISPR"), "Krispers Vorteil", "CRISPRs Vorteil"),
        (("Phagozüt", "Phagozyt"), "zwei Phagozüten", "zwei Phagozyten"),
        (("Zitoplasma", "Zytoplasma"), "des Zitoplasmas", "des Zytoplasmas"),
        (("Mitose", "Meiose"), "beide Mitosen", "beide Meiosen"),
        (("Reis", "Preis"), "eine Reise", "eine Reise"),
        (("Link", "Ling"), "Links steht es", "Links steht es"),
        (("Fall", "Wall"), "Falls es regnet", "Falls es regnet"),
        (("bericht", "Gericht"), "wir berichten", "wir berichten"),
        (("Hau", "Hao"), "Das Haus", "Das Haus"),
        (("Krisper", "Krebs"), "des Krispers", "des Krispers"),
    ],
)
def test_inflection_is_kept_only_where_it_is_safe(entry, text, expected):
    assert Vocabulary([entry]).apply(text) == expected


def test_several_words_become_one():
    result = Vocabulary([("crisp er", "CRISPR")]).apply_to_words(words("mit crisp er, sagt er"))
    assert [(word.start, word.end, word.text) for word in result] == [
        (0.0, 0.5, "mit"),
        (1.0, 2.5, "CRISPR,"),
        (3.0, 3.5, "sagt"),
        (4.0, 4.5, "er"),
    ]


def test_one_word_becomes_several():
    result = Vocabulary([("pehwert", "pH Wert")]).apply_to_words(words("der pehwert steigt"))
    assert [word.text for word in result] == ["der", "pH", "Wert", "steigt"]
    assert result[1].start == 1.0
    assert result[1].end == result[2].start
    assert result[2].end == 1.5


def test_words_keep_their_own_times_when_the_count_stays():
    result = Vocabulary([("meier otto", "Maier Otto")]).apply_to_words(words("Herr meier otto kommt"))
    assert [(word.start, word.text) for word in result][1:3] == [(1.0, "Maier"), (2.0, "Otto")]


def test_words_and_text_agree_on_random_input():
    chance = random.Random(3)
    pieces = "a b c a-b a, b. ab (a b) a-b-c Krispers Krisper-a c, b-"
    vocabulary = Vocabulary([("a b", "X"), ("b", "Y Z"), ("a b c", "W"), ("c a", "a"), ("Krisper", "CRISPR")])
    for _ in range(3000):
        source = words(" ".join(chance.choices(pieces.split(), k=chance.randint(1, 10))))
        result = vocabulary.apply_to_words(source)
        text = " ".join(word.text for word in source)
        assert " ".join(word.text for word in result) == vocabulary.apply(text)
        assert result[0].start == source[0].start
        assert result[-1].end == source[-1].end
        times = [moment for word in result for moment in (word.start, word.end)]
        assert times == sorted(times)


def test_lookup_finds_everything_a_single_large_pattern_would_find():
    chance = random.Random(5)
    pieces = "a A ab Abs ß ẞ ss ſ İ i ı K \u212a c++ .net -a a- _a a1 é e\u0301 Haus Hause Häuser node.js"
    marks = ["", "", "", ".", ",", "-", "s", "n", "en", "es", "E", "'", "\u00a0", "++", "\u2011"]

    def phrase():
        return chance.choice(["", " ", "-"]).join(chance.choices(pieces.split(), k=chance.randint(1, 3)))

    for _ in range(1500):
        vocabulary = Vocabulary([(phrase(), phrase()) for _ in range(chance.randint(1, 6))])
        ranked = dict(pair for group in vocabulary._by_first_word.values() for pair in group)
        entries = [ranked[rank] for rank in sorted(ranked)]
        large = re.compile(
            r"(?<!\w)(?:" + "|".join(f"({entry.pattern.pattern})" for entry in entries) + ")", re.IGNORECASE
        )

        def written(match, entries=entries):
            entry = entries[match.lastindex - 1]
            return entry.written if entry.is_heard else match.group()

        text = " ".join(
            chance.choice(pieces.split()) + chance.choice(marks) for _ in range(chance.randint(1, 15))
        )
        assert vocabulary.apply(text) == large.sub(written, text), text


def test_only_entries_that_can_match_cost_time():
    vocabulary = Vocabulary([(f"wort{number} eins", f"Wort {number}") for number in range(3000)])
    assert vocabulary.apply("Das wort7 eins und wort8 zwei.") == "Das Wort 7 und wort8 zwei."
    entries = [entry for group in vocabulary._by_first_word.values() for _, entry in group]
    assert len(entries) == 6000
    assert sum("pattern" in vars(entry) for entry in entries) == 2
