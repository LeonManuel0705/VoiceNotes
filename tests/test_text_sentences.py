import pytest

from voicenotes.text.sentences import is_sentence_end


def ends(text):
    tokens = text.split()
    return [tokens[index] for index in range(len(tokens)) if is_sentence_end(tokens, index)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Das geht z. B. so. Dann weiter.", ["so.", "weiter."]),
        ("Dr. Müller und Prof. Dr. Meier kamen. Gut.", ["kamen.", "Gut."]),
        ("Am 3. Mai beginnt es. Im 19. Jahrhundert auch.", ["es.", "auch."]),
        ("Äpfel, Birnen etc. sind Obst.", ["Obst."]),
        ("Äpfel, Birnen etc. Das ist Obst.", ["etc.", "Obst."]),
        ("Wir haben 12. Und jetzt weiter.", ["12.", "weiter."]),
        ("Das war 1989. Danach kam mehr.", ["1989.", "mehr."]),
        ("Wilhelm II. floh. Es kostet 3,50. Gut.", ["floh.", "3,50.", "Gut."]),
        ("Vitamin C. Das hilft.", ["C.", "hilft."]),
        ("Siehe Abb. 3 und S. 12, Nr. 4. Aufgabe.", ["Aufgabe."]),
        ("„Kommst du?“ fragte er. „Ja.“ Dann ging er.", ["er.", "„Ja.“", "er."]),
        ("Ich dachte ... Häuser... Autos.", ["Autos."]),
        ("No. That is it. See No. 5 at 7 p.m. today.", ["No.", "it.", "today."]),
        ("Von 9 bis 10 Min. Pause.", ["Pause."]),
        ("Eine neue Art. Genau.", ["Art.", "Genau."]),
    ],
)
def test_sentence_ends(text, expected):
    assert ends(text) == expected
