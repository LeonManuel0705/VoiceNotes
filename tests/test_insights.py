import json

import pytest
from test_export import make_note, segment, speaker

from voicenotes.insights import InsightsError, summarise
from voicenotes.insights.answers import AnswerError, Task, parse_overview, parse_tasks
from voicenotes.insights.dates import LATER, asks_for_later
from voicenotes.insights.evidence import Evidence
from voicenotes.insights.exams import announces_exam, is_certain
from voicenotes.insights.passages import read_passages
from voicenotes.insights.summarise import WORDS_PER_PART
from voicenotes.insights.tasks import MOST_CANDIDATES
from voicenotes.insights.waivers import without_waived

LESSON = [
    "Guten Morgen, heute geht es um die Zellatmung und um die 38 ATP aus dem Lehrbuch.",
    "Zur Hausaufgabe. Bis Donnerstag bearbeitet ihr bitte im Buch auf Seite 84 die Aufgaben 2 und 3.",
    "Die Klausur ist am 22. Januar in der dritten Stunde. Bringt bitte einen Taschenrechner mit.",
]
START = [
    "Guten Morgen, heute geht es um die Zellatmung und um die 38 ATP aus dem Lehrbuch.",
    "Die Glykolyse läuft im Zellplasma ab, und dafür braucht die Zelle keinen Sauerstoff.",
    "Der Citratzyklus läuft dann in den Mitochondrien ab, das sind die Kraftwerke der Zelle.",
]
HOMEWORK = "Bis Donnerstag bearbeitet ihr bitte im Buch auf Seite 84 die Aufgaben 2 und 3."


ASSIGNED = {"who": "students", "when": "home", "valid": "yes"}
NOTHING = {"who": "nobody", "when": "past", "valid": "no"}


class FakeModel:
    name = "Fake 1B"

    def __init__(self, *answers, verdicts=None):
        self.answers = list(answers)
        self.verdicts = verdicts or {}
        self.questions = []
        self.judged = []
        self.loaded = 0

    def load(self):
        self.loaded += 1

    def generate(self, system, user, max_tokens):
        assert self.loaded == 1
        if '"who"' in user:
            self.judged.append(user)
            sentence = user.splitlines()[-1]
            answer = next((v for part, v in self.verdicts.items() if part in sentence), ASSIGNED)
        else:
            self.questions.append(f"{system}\n{user}")
            answer = self.answers.pop(0)
        return answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)

    def unload(self):
        self.loaded -= 1


def overview(summary="Es geht um Zellatmung.", key_points=("Zellen atmen.",), topics=()):
    return {"summary": summary, "key_points": key_points, "topics": topics}


def tasks(*pairs):
    return {"tasks": [{"task": task, "quote": quote} for task, quote in pairs]}


def lesson(*texts, **changes):
    segments = [segment(index, 101, text) for index, text in enumerate(texts or LESSON)]
    return make_note(segments=segments, insights=None) | changes


def found_tasks(*pairs, note=None, verdicts=None):
    model = FakeModel(overview(), tasks(*pairs), verdicts=verdicts)
    return [task["text"] for task in summarise(model, note or lesson())["tasks"]]


def evidence_of(*texts):
    return Evidence(read_passages(lesson(*texts)))


def test_result_has_the_insights_shape():
    points = ["Es gibt 38 ATP.", "Es gibt 38 ATP."]
    model = FakeModel(overview(key_points=points, topics=["Zellatmung"]), tasks())
    steps = []
    assert summarise(model, lesson(*START), steps.append) == {
        "summary": "Es geht um Zellatmung.",
        "key_points": ["Es gibt 38 ATP."],
        "tasks": [],
        "topics": ["Zellatmung"],
        "model": "Fake 1B",
    }
    assert steps[0] == 0 and steps[-1] == 1 and steps == sorted(steps)
    assert model.loaded == 0


def test_tasks_need_a_quote_from_the_transcript_and_keep_its_order():
    assert found_tasks(
        ("Taschenrechner mitbringen", "Bringt bitte einen Taschenrechner mit."),
        ("Seite 84, Aufgaben 2 und 3 bis Donnerstag", f"Frau Übel: {HOMEWORK.lower()}"),
        ("Referat über Gärung halten", "Mia hält nächste Woche ein Referat."),
        ("Zu kurz belegt", "Zur Hausaufgabe"),
    ) == ["Seite 84, Aufgaben 2 und 3 bis Donnerstag", "Taschenrechner mitbringen"]


def test_wording_that_adds_something_is_replaced_by_what_was_said():
    quote = "Bringt bitte morgen einen Taschenrechner mit."
    note = lesson(*START, quote)
    assert found_tasks(("Taschenrechner und Lineal mitbringen", quote), note=note) == [quote]


@pytest.mark.parametrize(
    "verdict",
    [
        ASSIGNED | {"when": "now"},
        ASSIGNED | {"when": "together"},
        ASSIGNED | {"who": "others"},
        ASSIGNED | {"valid": "no"},
        {"who": "others", "when": "exam", "valid": "yes"},
        "Keine Ahnung.",
    ],
)
def test_sentence_that_assigns_nothing_is_not_a_task(verdict):
    pairs = [
        ("Taschenrechner mitbringen", "Bringt bitte einen Taschenrechner mit."),
        ("Aufgaben 2 und 3", HOMEWORK),
    ]
    assert found_tasks(*pairs, verdicts={"Taschenrechner": verdict}) == [HOMEWORK]


def test_tasks_point_to_the_sentence_they_were_announced_in():
    model = FakeModel(overview(), tasks(("Aufgaben 2 und 3", HOMEWORK)))
    note = lesson()
    assert summarise(model, note)["tasks"] == [{"text": HOMEWORK, "segment_id": 1, "start": 11.0}]
    for item in note["segments"]:
        item["words"] = []
    model = FakeModel(overview(), tasks(("Aufgaben 2 und 3", HOMEWORK)))
    assert summarise(model, note)["tasks"] == [{"text": HOMEWORK, "segment_id": 1, "start": 10.0}]


def test_edited_segment_keeps_the_time_of_the_sentence():
    note = lesson()
    note["segments"][1]["text"] = f"Nun aber schnell zur Hausaufgabe. {HOMEWORK}"
    model = FakeModel(overview(), tasks(("Aufgaben 2 und 3", HOMEWORK)))
    assert summarise(model, note)["tasks"] == [{"text": HOMEWORK, "segment_id": 1, "start": 11.0}]


def test_sentence_across_two_segments_belongs_to_the_first():
    note = lesson(*START, "Gut. Lest bitte bis Freitag", "das ganze Kapitel vier.")
    sentence = "Lest bitte bis Freitag das ganze Kapitel vier."
    model = FakeModel(overview(), tasks(("Kapitel", sentence)))
    assert summarise(model, note)["tasks"] == [{"text": sentence, "segment_id": 3, "start": 30.5}]


@pytest.mark.parametrize(
    "sentence",
    [
        "Wir schreiben am 9. Dezember, das ist jetzt fest.",
        "Die Arbeit schreiben wir am 9. Dezember.",
        "Und die Klausur schreiben wir am Freitag, den 22. Januar, in der dritten Stunde.",
        "Also Montag schreiben wir den Vokabeltest.",
        "Wir schreiben am neunten Dezember die nächste Klassenarbeit.",
        "Wir schreiben dann nächsten Mittwoch in der ersten Stunde.",
        "Den Test schreiben wir am 3.5. um 8 Uhr.",
    ],
)
def test_german_exam_announcements_are_recognised(sentence):
    assert announces_exam(sentence)
    verdict = {sentence: ASSIGNED | {"when": "now"}}
    assert found_tasks(("Klausur", sentence), note=lesson(*START, sentence), verdicts=verdict) == [sentence]


@pytest.mark.parametrize(
    "sentence",
    [
        "Wir schreiben am Donnerstag das Protokoll zu Ende.",
        "Die Hausarbeit schreiben wir am Montag gemeinsam.",
        "Das schreiben wir am Montag ab.",
        "Wir schreiben den 9. November 1918, und der Kaiser ist weg.",
        "Wir schreiben am 9. Dezember nicht.",
        "Vielleicht schreiben wir am Montag.",
        "Wir schreiben bald eine Klausur.",
        "Schreiben wir am Montag?",
        "Am Montag geht es weiter, und jetzt schreiben wir die Formel auf.",
        "Wir schreiben am Dienstag Briefe an den Bürgermeister.",
        "Wir schreiben Montag den 12. Mai.",
        "Wir schreiben heute Montag, den 12. Mai.",
    ],
)
def test_ordinary_writing_is_left_to_the_model(sentence):
    assert not announces_exam(sentence)


@pytest.mark.parametrize(
    "sentence",
    [
        "Wir schreiben am Freitag, den 9. Dezember, in der dritten Stunde.",
        "Wir schreiben am Freitag die Arbeit, und da kommt alles aus Kapitel drei dran.",
        "Passt auf, ihr Lieben, wir schreiben am Freitag die Arbeit.",
        "Nein, wir schreiben am Mittwoch.",
    ],
)
def test_clear_exam_dates_need_no_judge(sentence):
    assert is_certain(sentence, ["Bereitet euch gut vor.", "Oh nein!"])


@pytest.mark.parametrize(
    ("sentence", "following"),
    [
        ("Ich dachte, wir schreiben am Freitag die Arbeit.", "Nein, das war die andere Gruppe."),
        ("Mir hat jemand gesagt, wir schreiben am Dienstag den Test.", "Das stimmt nicht."),
        ("Wenn alle krank sind, schreiben wir am Freitag die Arbeit.", "Gut."),
        ("Im Plan steht, wir schreiben am Freitag die Arbeit.", "Gut."),
        ("Wir schreiben am Montag die Arbeit, glaube ich.", "Gut."),
        ("Wir schreiben am Montag die Arbeit, das ist aber noch nicht sicher.", "Gut."),
        ("Wir schreiben am Montag die Arbeit.", "Moment, das muss ich noch klären."),
        ("Wir schreiben am Montag die Arbeit.", "Der Termin wird vielleicht verschoben."),
        ("Wir schreiben am Montag die Klausur.", "Das stimmt gar nicht."),
        ("Wir schreiben am Montag die Klausur.", "Nein, das war die 10b, Entschuldigung."),
        ("Wir schreiben Montag den 12. Mai.", "Gut."),
    ],
)
def test_doubtful_exam_dates_are_not_listed_against_the_judge(sentence, following):
    note = lesson(*START, f"{sentence} {following}")
    assert found_tasks(("Prüfung", sentence), note=note, verdicts={sentence: NOTHING}) == []


TEACHER, STUDENT = 101, 102
EXAM = "Wir schreiben am Montag die Klausur."


def talk(*turns):
    turns = [(TEACHER, " ".join(START)), *turns]
    segments = [segment(index, who, text) for index, (who, text) in enumerate(turns)]
    present = [speaker(who - 100) for who in sorted({who for who, _ in turns} - {None})]
    return make_note(segments=segments, speakers=present, insights=None)


@pytest.mark.parametrize(
    "turns",
    [
        [(STUDENT, "Moment, am Dienstag.")],
        [(STUDENT, "Nein, am Dienstag!"), (TEACHER, "Doch, am Montag.")],
        [(STUDENT, "Moment, Dienstag?"), (TEACHER, "Nein, Montag.")],
        [(STUDENT, "Können wir am Mittwoch schreiben?"), (TEACHER, "Nein, am Montag.")],
        [(TEACHER, "Nein, am Dienstag habt ihr frei.")],
        [(TEACHER, "Moment, am Dienstag ist ja Wandertag.")],
        [(TEACHER, "Nein, wir schreiben am Dienstag nicht.")],
        [(TEACHER, "Moment, am Dienstag, da ist ja Wandertag.")],
        [(TEACHER, "Nein, am Freitag, da ist Zeugnisausgabe.")],
        [(TEACHER, "Moment, Mittwoch, da ist doch schon die Mathearbeit.")],
        [(TEACHER, "Entschuldigung, am Freitag, das ist ein Feiertag.")],
        [(TEACHER, "Sorry, am Donnerstag, was war da noch mal.")],
        [(TEACHER, "Quatsch, am 12. Januar, da fängt das Praktikum an.")],
        [(TEACHER, "Moment, bis Dienstag, da müsst ihr mir noch die Zettel geben.")],
        [(TEACHER, "Moment, bis Dienstag.")],
        [(TEACHER, "Nein, am Dienstag, am Dienstag ist Sportfest.")],
        [(TEACHER, "Moment, am Freitag, am Freitag habt ihr ja frei.")],
        [(TEACHER, "Moment, am Dienstag, Mittwoch, da bin ich nicht da.")],
        [(None, "Nein, Dienstag.")],
    ],
)
def test_other_dates_nearby_leave_the_exam_to_the_judge(turns):
    note = talk((TEACHER, EXAM), *turns)
    others = {text: NOTHING for _, text in turns}
    assert found_tasks(note=note, verdicts=others) == [EXAM]
    assert found_tasks(note=note, verdicts=others | {EXAM: NOTHING}) == []


@pytest.mark.parametrize(
    "turns",
    [
        [(STUDENT, "Moment, Dienstag?"), (TEACHER, "Montag.")],
        [(STUDENT, "Oh nein, am Montag?")],
        [(TEACHER, "Ach nein, am Mittwoch?")],
        [(STUDENT, "Oh nein, und am Dienstag ist auch noch Mathe.")],
    ],
)
def test_questions_and_groans_raise_no_doubt(turns):
    assert found_tasks(note=talk((TEACHER, EXAM), *turns), verdicts={EXAM: NOTHING}) == [EXAM]


@pytest.mark.parametrize(
    "turns",
    [
        [(STUDENT, "Nein, bis Dienstag!"), (TEACHER, "Doch, bis Montag.")],
        [(TEACHER, "Wir sehen uns am Donnerstag. Ach nein, am Freitag.")],
        [(STUDENT, "Ist am Freitag frei?"), (TEACHER, "Nein, am Donnerstag.")],
        [(TEACHER, "Ach nein, am Dienstag, da bin ich nicht da.")],
        [(TEACHER, "Moment, am Dienstag, da ist Elternabend.")],
        [(TEACHER, "Nein, am Dienstag, am Dienstag ist Wandertag.")],
        [(TEACHER, "Ach nein, am Mittwoch, da sehen wir uns nicht.")],
    ],
)
def test_other_dates_nearby_leave_the_homework_alone(turns):
    homework = "Lest bis Montag Seite 12."
    model = FakeModel(overview(), tasks(("Seite 12", homework)))
    note = talk((TEACHER, homework), *turns)
    assert [task["text"] for task in summarise(model, note)["tasks"]] == [homework]
    assert len(model.judged) == 1


def test_a_second_deadline_leaves_the_first_one_alone():
    said = "Lest bis Montag Seite 12. Moment, bis Mittwoch, da brauche ich noch eure Unterschriften."
    assert evidence_of(said).sentence(0) == "Lest bis Montag Seite 12."


def test_judge_sees_a_date_that_may_not_be_a_correction():
    homework, remark = "Lest bis Montag Seite 12.", "Ach nein, am Dienstag, da bin ich nicht da."
    model = FakeModel(overview(), tasks(("Seite 12", homework)))
    summarise(model, lesson(*START, f"{homework} {remark}"))
    assert f"{homework} {remark}" in model.judged[0]


def test_a_date_alone_is_not_a_task():
    note = talk(
        (TEACHER, "Lest bis Montag Seite 12."), (STUDENT, "Nein, bis Dienstag!"), (TEACHER, "Montag.")
    )
    pairs = [("Seite 12", "Lest bis Montag Seite 12."), ("Bis Dienstag", "Nein, bis Dienstag!")]
    assert found_tasks(*pairs, note=note) == ["Lest bis Montag Seite 12."]


@pytest.mark.parametrize(
    "correction",
    [
        "Ach nein, Entschuldigung, am Mittwoch.",
        "Nein, die ist am Mittwoch.",
        "Nein, wir schreiben sie am Mittwoch.",
        "Quatsch, die Klausur ist erst am Mittwoch.",
        "Bereitet euch gut vor. Moment, am Mittwoch.",
    ],
)
def test_the_speaker_can_correct_the_exam_date(correction):
    note = talk((TEACHER, f"{EXAM} {correction}"), (STUDENT, "Gut."))
    assert found_tasks(note=note, verdicts={EXAM: NOTHING}) == ["Wir schreiben am Mittwoch die Klausur."]


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        (
            "Wir schreiben am Montag die Klausur. Ach nein, Entschuldigung, am Mittwoch.",
            "Wir schreiben am Mittwoch die Klausur.",
        ),
        (
            "Wir schreiben am Montag die Klausur. Ach nein. Entschuldigung. Am Mittwoch.",
            "Wir schreiben am Mittwoch die Klausur.",
        ),
        (
            "Wir schreiben am Montag, nein, am Mittwoch die Klausur.",
            "Wir schreiben am Mittwoch die Klausur.",
        ),
        (
            "Wir schreiben am Montag die Klausur. Nein, Moment, am Mittwoch, am Montag ist der Raum belegt.",
            "Wir schreiben am Mittwoch die Klausur.",
        ),
        (
            "Wir schreiben am 9. Dezember, ach nein, am 12. Dezember.",
            "Wir schreiben am 12. Dezember.",
        ),
        (
            "Am Montag, nein, am Dienstag habt ihr frei, schreiben wir.",
            "Am Montag, nein, am Dienstag habt ihr frei, schreiben wir.",
        ),
        ("Bis Montag lest ihr Seite 12. Entschuldigung, bis Mittwoch.", "Bis Mittwoch lest ihr Seite 12."),
        ("The test is on Monday. Sorry, Tuesday.", "The test is on Tuesday."),
        (
            "Wir schreiben am Montag die Klausur. Nein, am Mittwoch. Quatsch, am Dienstag.",
            "Wir schreiben am Dienstag die Klausur.",
        ),
        ("Lest bis Montag Seite 12. Quatsch, bis Dienstag.", "Lest bis Dienstag Seite 12."),
        ("Lest bis Montag Seite 12. Ist am Freitag frei? Nein, am Mittwoch.", "Lest bis Montag Seite 12."),
        ("The test is on Monday. No, sorry, on Wednesday.", "The test is on Wednesday."),
        (
            "Lest bis Montag Seite 12. Entschuldigung, bis Mittwoch, da haben wir uns wieder.",
            "Lest bis Mittwoch Seite 12.",
        ),
        (
            "Wir schreiben am Montag die Klausur. Nein, am Dienstag, nicht am Montag.",
            "Wir schreiben am Dienstag die Klausur.",
        ),
        (
            "Wir schreiben am Montag die Klausur. Moment, am Freitag, in der zweiten Stunde.",
            "Wir schreiben am Freitag die Klausur.",
        ),
        (
            "Wir schreiben am Montag die Klausur. Nein, am Freitag, Entschuldigung.",
            "Wir schreiben am Freitag die Klausur.",
        ),
        (
            "Wir schreiben am Montag die Klausur. Moment, am Freitag, da habe ich mich vertan.",
            "Wir schreiben am Freitag die Klausur.",
        ),
        ("The test is on Monday. Sorry, on Tuesday, that was wrong.", "The test is on Tuesday."),
        (
            "Wir schreiben am Montag die Klausur. Nein, Dienstag, um 8.",
            "Wir schreiben am Dienstag die Klausur.",
        ),
        (
            "Wir schreiben am Montag die Klausur. Ach nein, Freitag, weil Montag frei ist.",
            "Wir schreiben am Freitag die Klausur.",
        ),
        ("Lest bis Montag Seite 12. Nein, bis Freitag, das reicht auch.", "Lest bis Freitag Seite 12."),
    ],
)
def test_corrected_date_replaces_the_wrong_one(said, expected):
    note = lesson(*START, said)
    model = FakeModel(overview(), tasks(("Termin am Montag", " ".join(said.split()[:6]))))
    [task] = summarise(model, note)["tasks"]
    assert task == {"text": expected, "segment_id": 3, "start": 30.0}


def test_quote_of_a_correction_points_to_the_corrected_sentence():
    said = "Wir schreiben am Montag die Klausur. Ach nein, Entschuldigung, am Mittwoch. Gut."
    assert evidence_of(said).best_sentence(Task("Klausur", "Ach nein, Entschuldigung, am Mittwoch.")) == 0


def test_exam_date_is_found_even_if_the_model_overlooks_it():
    sentence = "Und bitte merken: Wir schreiben am 9. Dezember."
    assert found_tasks(note=lesson(*START, sentence)) == [sentence]


def test_things_to_bring_count_as_a_task():
    sentence = "Morgen messen wir, bringt also bitte ein Lineal mit."
    verdict = {"who": "students", "when": "bring", "valid": "yes"}
    note = lesson(*START, sentence)
    assert found_tasks(("Lineal", sentence), note=note, verdicts={sentence: verdict}) == [sentence]
    for change in ({"who": "teacher"}, {"who": "others"}, {"valid": "no"}):
        assert found_tasks(("Lineal", sentence), note=note, verdicts={sentence: verdict | change}) == []


@pytest.mark.parametrize("language", ["de", "en"])
def test_judge_can_tell_bringing_from_doing_something_together(language):
    model = FakeModel(overview(), tasks(("Aufgaben 2 und 3", HOMEWORK)))
    summarise(model, lesson(language=language))
    assert '"bring" (' in model.judged[0] and '"together" (' in model.judged[0]


def test_homework_is_found_even_if_the_model_overlooks_it():
    assert found_tasks(note=lesson(*START, HOMEWORK, "Ihr wart am Montag laut.")) == [
        HOMEWORK,
        "Ihr wart am Montag laut.",
    ]
    verdicts = {"laut": NOTHING}
    assert found_tasks(note=lesson(*START, HOMEWORK, "Ihr wart am Montag laut."), verdicts=verdicts) == [
        HOMEWORK
    ]


def test_work_without_a_later_time_nearby_is_no_task():
    sentence = "Schreibt den Gedanken bitte in euer Heft."
    model = FakeModel(overview(), tasks(("Gedanken aufschreiben", sentence)))
    assert summarise(model, lesson(*START, sentence, "Gut."))["tasks"] == []
    assert model.judged == []
    note = lesson(*START, "Das ist für die nächste Stunde.", sentence)
    assert found_tasks(("Gedanken aufschreiben", sentence), note=note) == [sentence]


@pytest.mark.parametrize(
    ("language", "sentence"),
    [
        ("de", "Heute Abend lest ihr Seite 12 und 13."),
        ("de", "In zwei Wochen gebt ihr das Referat ab."),
        ("de", "In einem Monat haltet ihr eure Vorträge."),
        ("de", "Übernächste Woche bringt ihr das Geld mit."),
        ("de", "Ende der Woche gebt ihr mir die Hefte."),
        ("de", "In 14 Tagen haltet ihr die Vorträge."),
        ("de", "Für die Klausur lernt ihr Kapitel drei und vier."),
        ("de", "Am zwanzigsten bringt ihr das Geld mit."),
        ("de", "Nach Ostern gebt ihr die Lesetagebücher ab."),
        ("en", "Read chapter three tonight."),
        ("en", "In two weeks you hand in the essay."),
        ("en", "Hand in the forms at the end of the month."),
        ("en", "Finish the worksheet after school."),
        ("en", "Please bring your books in March."),
        ("en", "Bring your trainers on the fifth."),
    ],
)
def test_later_times_are_recognised(language, sentence):
    note = lesson(*START, sentence, language=language)
    assert found_tasks(("Aufgabe", sentence), note=note) == [sentence]


@pytest.mark.parametrize(
    "sentence", ["Im August 1914 waren alle begeistert.", "In March 1933 you had to vote."]
)
def test_a_month_of_the_past_is_no_later_time(sentence):
    assert not asks_for_later(sentence)
    assert not LATER.search(sentence)


def test_languages_without_known_dates_leave_the_time_to_the_judge():
    sentence = "Lisez le chapitre quatre pour jeudi."
    pairs = [("Lire le chapitre quatre", sentence)]
    assert found_tasks(*pairs, note=lesson(*START, sentence, language="fr")) == ["Lire le chapitre quatre"]
    assert found_tasks(*pairs, note=lesson(*START, sentence, language="en")) == []


def test_exam_date_counts_as_a_task():
    verdicts = {"Klausur": {"who": "teacher", "when": "exam", "valid": "yes"}, HOMEWORK: NOTHING}
    exam = "Die Klausur ist am 22. Januar in der dritten Stunde."
    assert found_tasks(("Klausur", exam), verdicts=verdicts) == [exam]


@pytest.mark.parametrize(
    "sentence",
    [
        "Die Aufgabe 4 könnt ihr weglassen.",
        "Ihr müsst das bis Freitag nicht abschreiben.",
        "Das Blatt braucht ihr nicht mehr zu machen.",
        "Der Test am Montag fällt aus.",
        "Wer möchte, liest bis Montag das ganze Buch.",
        "Das sollte eigentlich am Montag fertig sein.",
        "Bis Montag gibt es keine Hausaufgaben.",
        "Ihr habt bis Montag nichts auf.",
        "There is no homework for Monday.",
        "You don't need to hand that in on Monday.",
        "You can skip page 12 for Monday.",
        "Könnt ihr das bis Montag machen?",
    ],
)
def test_waived_tasks_and_questions_never_reach_the_model(sentence):
    model = FakeModel(overview(), tasks(("Aufgabe", sentence)))
    assert summarise(model, lesson(*START, sentence))["tasks"] == []
    assert model.judged == []


@pytest.mark.parametrize(
    "sentence",
    [
        "Unterstreicht bis Montag alle Adjektive im Text.",
        "Streicht bis Montag im Text alle Nebensätze an.",
        "Ihr müsst bis Freitag das Gedicht auswendig können und nicht nur ablesen.",
        "Ihr müsst bis Montag Seite 12 lesen und dabei nicht spicken.",
        "Ihr müsst bis Montag nicht mehr als eine Seite schreiben.",
        "Eigentlich reicht es, wenn ihr bis Montag Seite 12 lest.",
        "Lest bis Montag das Kapitel über das freiwillige soziale Jahr.",
        "Wir schreiben am Montag zusammen mit der Parallelklasse die Arbeit.",
        "For Monday you are supposed to read chapter three.",
        "Don't forget you have to hand in the essay on Monday.",
        "Cancel down all the fractions on page 12 for Monday.",
        "If you want to pass, learn the words by Monday.",
        "Bitte lest das Kapitel bis Montag, das ist nicht freiwillig.",
        "Bringt am Montag alles mit und lasst nichts weg.",
        "Lasst bis Montag keine Aufgabe weg.",
        "Bring the slips by Friday or the trip will be cancelled.",
        "Macht das bis Montag fertig, das ist keine Hausaufgabe für die Note.",
    ],
)
def test_homework_that_only_sounds_waived_reaches_the_judge(sentence):
    assert without_waived(sentence) == sentence
    assert found_tasks(("Aufgabe", sentence), note=lesson(*START, sentence)) == [sentence]


@pytest.mark.parametrize(
    ("sentence", "remaining"),
    [
        ("Lest bis Montag Seite 12, die Aufgabe 4 könnt ihr weglassen.", "Lest bis Montag Seite 12."),
        ("Lest bis Montag Seite 12, und wer möchte, macht noch Aufgabe 5.", "Lest bis Montag Seite 12."),
        ("Ihr müsst nicht Seite 12, sondern Seite 13 bis Montag lesen.", "Seite 13 bis Montag lesen."),
        ("Am Montag fällt Mathe aus, lest bitte das Kapitel zu Ende.", "lest bitte das Kapitel zu Ende."),
        ("Read page 12 for Monday, you can skip page 13.", "Read page 12 for Monday."),
        (
            "Ihr braucht für Montag kein Buch, aber bitte einen Taschenrechner.",
            "bitte einen Taschenrechner.",
        ),
        (
            "Wer möchte, kann mehr machen, aber alle lesen bis Montag Seite 12.",
            "alle lesen bis Montag Seite 12.",
        ),
        ("Wer möchte, liest bis Montag das ganze Buch.", ""),
        ("Wer eine Gitarre hat, darf sie am Freitag gern mitbringen, das ist aber kein Muss.", ""),
        ("Lest Seite 12 bis Montag, ach nein, das lassen wir weg.", ""),
        ("Read page 12 for Monday, but it is optional.", ""),
        ("Macht Aufgabe 3 bis Montag, Aufgabe 4, die könnt ihr weglassen.", "Macht Aufgabe 3 bis Montag."),
        ("Ihr müsst am Freitag nichts mitbringen.", ""),
        ("Lest bis Montag Seite 12, wenn ihr wollt.", ""),
        ("Die Aufgabe 4, die könnt ihr weglassen.", ""),
        ("Die Aufgabe 4 könnt ihr weglassen, die machen wir zusammen in der Stunde.", ""),
        ("I wanted you to do page 23 as well, but skip that one.", ""),
        ("You were supposed to do that by Monday.", ""),
        ("Lest bis Montag Seite 12, aber das müsst ihr nicht aufschreiben.", "Lest bis Montag Seite 12."),
        ("Lest bis Montag Seite 12 aber das müsst ihr nicht aufschreiben.", "Lest bis Montag Seite 12."),
        ("Lest bis Montag Seite 12 das müsst ihr nicht aufschreiben.", "Lest bis Montag Seite 12."),
        ("Bringt am Mittwoch Kleber mit, aber den müsst ihr nicht kaufen.", "Bringt am Mittwoch Kleber mit."),
        (
            "Macht bis Donnerstag Aufgabe 5, aber das muss nicht schön aussehen.",
            "Macht bis Donnerstag Aufgabe 5.",
        ),
        (
            "Lest bis Montag Seite 12, macht Aufgabe 3, das müsst ihr nicht abschreiben.",
            "Lest bis Montag Seite 12, macht Aufgabe 3.",
        ),
        (
            "Bringt bis Mittwoch fünf Euro mit, das muss nicht passend sein.",
            "Bringt bis Mittwoch fünf Euro mit.",
        ),
        ("Ihr müsst nicht Seite 3 aber Seite 4 bis Montag lesen.", "Seite 4 bis Montag lesen."),
        (
            "Lest bis Montag den Artikel, die Fremdwörter, die müsst ihr nicht alle verstehen.",
            "Lest bis Montag den Artikel.",
        ),
        (
            "Das Buch lest ihr bis Montag, das müsst ihr nicht zusammenfassen.",
            "Das Buch lest ihr bis Montag.",
        ),
        ("Finish the poster by Friday, but it doesn't have to be pretty.", "Finish the poster by Friday."),
        ("Lest bis Montag Seite 12, macht Aufgabe 3, das müsst ihr nicht machen.", ""),
        ("Das Plakat bis Mittwoch, das müsst ihr nicht mehr machen.", ""),
        ("Aufgabe 7 bis Montag, das lassen wir weg.", ""),
        ("Number six for Monday, you don't have to do that.", ""),
        ("Nein, die Aufgabe 4 braucht ihr nicht zu machen.", ""),
        ("Lest bis Montag Seite 12, nein, braucht ihr nicht zu machen.", ""),
        ("Lest bis Montag Seite 12, aber nur, wenn ihr wollt.", ""),
        ("Die Parallelklasse muss bis Mittwoch ein Plakat machen, ihr nicht.", ""),
        ("Macht bis Montag Aufgabe 4, das gilt nur für die Parallelklasse.", ""),
        ("Macht bis Montag Aufgabe 4, das macht die Parallelklasse auch.", "Macht bis Montag Aufgabe 4."),
        ("Write the essay by Friday, that worked well in the other class.", "Write the essay by Friday."),
        ("Macht Aufgabe 3 für morgen, ach nein, die ist gestrichen, die machen wir zusammen.", ""),
        ("Am Freitag müsst ihr keine Turnschuhe mitbringen, die sind in der Halle.", ""),
        ("Das Buch braucht ihr am Montag nicht, das ist in der Bücherei.", ""),
        ("Macht bis Dienstag die Übung 4, Übung 5 braucht ihr nicht.", "Macht bis Dienstag die Übung 4."),
        (
            "Lest bis Montag Seite 12, aber das müsst ihr nicht.",
            "Lest bis Montag Seite 12, aber das müsst ihr nicht.",
        ),
        (
            "Lest bis Montag Seite 12 aber schreibt nichts auf.",
            "Lest bis Montag Seite 12 aber schreibt nichts auf.",
        ),
        ("Lest bis Montag Seite 12, das solltet ihr eigentlich schaffen.", "Lest bis Montag Seite 12."),
        (
            "Den Text auf Seite 12 bis Montag, den müsst ihr nicht abschreiben.",
            "Den Text auf Seite 12 bis Montag, den müsst ihr nicht abschreiben.",
        ),
        ("Do page 12 at home, that was supposed to be for today.", "Do page 12 at home."),
        (
            "Ihr müsst bis Montag nichts schreiben, nur lesen.",
            "Ihr müsst bis Montag nichts schreiben, nur lesen.",
        ),
        (
            "Das Blatt müsst ihr nicht abgeben, das müsst ihr nur bis Montag lesen.",
            "Das Blatt müsst ihr nicht abgeben, das müsst ihr nur bis Montag lesen.",
        ),
    ],
)
def test_only_the_part_that_still_holds_is_judged(sentence, remaining):
    assert without_waived(sentence) == remaining
    model = FakeModel(overview(), tasks(("Aufgabe", sentence)))
    found = summarise(model, lesson(*START, sentence))["tasks"]
    assert [task["text"] for task in found] == ([sentence] if remaining else [])
    assert [question.splitlines()[-1].split("Satz: ")[-1] for question in model.judged] == (
        [remaining] if remaining else []
    )


@pytest.mark.parametrize("quote", ["Lest bitte bis Montag die Seite 40.", "Lest das wirklich gründlich."])
def test_question_of_a_student_does_not_take_the_place_of_the_homework(quote):
    question = "Müssen wir die Seite 40 bis Montag lesen oder nur überfliegen?"
    note = lesson(*START, f"Lest bitte bis Montag die Seite 40. {question} Lest das wirklich gründlich.")
    assert found_tasks(("Seite 40 bis Montag lesen", quote), note=note) == ["Seite 40 bis Montag lesen"]


@pytest.mark.parametrize(
    ("text", "count"),
    [
        ("Macht bis Montag Seite 40. Müssen wir das abgeben?", 2),
        ("Macht bis Montag die Aufgaben 2 und 3. Gibt es Fragen?", 2),
        ("Das war im 19. Jahrhundert so.", 1),
        ("Wir treffen uns zur 3. Stunde.", 1),
        ("Macht Aufgabe 3 bis 12. Dezember bitte fertig.", 1),
        ("Lest Seite 40 bis 12. Januar bitte durch.", 1),
    ],
)
def test_page_number_can_end_a_sentence(text, count):
    assert len(evidence_of(text).indices(bool)) == count


def test_everything_the_model_named_is_judged():
    homework = "Lest bis Montag das Kapitel zu Ende."
    others = [f"Schlagt bis dahin bitte Seite {number} auf." for number in range(20, 70)]
    pairs = [(text, text) for text in (homework, *others, HOMEWORK)]
    note = lesson(*START, " ".join(quote for _, quote in pairs))
    model = FakeModel(overview(), tasks(*pairs), verdicts={"Schlagt": ASSIGNED | {"when": "now"}})
    assert [task["text"] for task in summarise(model, note)["tasks"]] == [homework, HOMEWORK]
    assert len(model.judged) == len(pairs)


def test_dates_the_model_did_not_name_never_push_out_the_homework():
    homework = "Lest bitte zu Hause Seite 12."
    history = " ".join(f"Im August waren alle in Stadt {number} begeistert." for number in range(20, 65))
    model = FakeModel(overview(), tasks(("Seite 12 lesen", homework)), verdicts={"begeistert": NOTHING})
    found = summarise(model, lesson(*START, f"{homework} {history}"))["tasks"]
    assert [task["text"] for task in found] == ["Seite 12 lesen"]
    assert len(model.judged) == MOST_CANDIDATES


def test_moved_deadline_is_taken_from_the_sentence_with_the_new_date():
    old = "Das sollte eigentlich am Montag fertig sein."
    note = lesson(*START, f"{old} Gebt den Aufsatz am Freitag ab.")
    assert found_tasks(("Aufsatz bis Freitag", old), note=note) == ["Aufsatz bis Freitag"]


def test_only_the_assigning_sentence_of_a_long_quote_is_kept():
    text = "Zeichnet die Karte bis Montag fertig. Die ist ja wirklich schön geworden."
    assert found_tasks(("Karte fertig zeichnen", text), note=lesson(*START, text)) == [
        "Zeichnet die Karte bis Montag fertig."
    ]


def test_sentence_that_points_back_is_shown_with_the_one_before():
    text = "Eure Karten sind noch nicht fertig. Die zeichnet ihr bitte bis Montag zu Ende."
    note = lesson(*START, text)
    assert found_tasks(("Karten zeichnen", "Die zeichnet ihr bitte bis Montag zu Ende."), note=note) == [text]


def test_judge_sees_the_sentence_in_its_context():
    model = FakeModel(overview(), tasks(("Hausaufgaben", HOMEWORK)))
    note = lesson(speakers=[speaker(1), speaker(2)])
    summarise(model, note)
    assert "Stimme 1: Guten Morgen" in model.judged[0]
    assert "Bringt bitte einen Taschenrechner mit." in model.judged[0]
    assert model.judged[0].endswith(HOMEWORK)


def test_task_with_a_wrong_date_is_replaced_by_what_was_said():
    note = lesson(*START, LESSON[2])
    assert found_tasks(("Klausur am 23. Januar", "Die Klausur ist am 22. Januar"), note=note) == [
        "Die Klausur ist am 22. Januar in der dritten Stunde."
    ]


def test_vague_task_is_replaced_by_the_sentence_with_the_details():
    assert found_tasks(("Hausaufgaben bearbeiten", "auf Seite 84 die Aufgaben 2 und 3.")) == [HOMEWORK]


def test_deadline_in_the_next_sentence_is_found():
    quote = "Dazu schreibt ihr ein Protokoll mit Deutung."
    note = lesson(*START, f"{quote} Das Protokoll gebt ihr bis Freitag ab.")
    assert found_tasks(("Protokoll zum Hefeversuch abgeben", quote), note=note) == [
        quote,
        "Das Protokoll gebt ihr bis Freitag ab.",
    ]


def test_same_task_is_listed_once():
    assert found_tasks(("Hausaufgaben", HOMEWORK), ("Aufgaben bearbeiten", HOMEWORK)) == [HOMEWORK]


def test_slightly_wrong_quote_points_to_its_own_sentence():
    text = "Das war die Pause. Die Klausur schreiben wir am 22. Januar. Gut, und die Pause ist um."
    task = Task("Klausur schreiben", "die Klausur, die schreiben wir am 22. Januar")
    assert evidence_of(text).best_sentence(task) == 1


def test_scattered_words_are_not_a_quote():
    evidence = evidence_of("Bis dann kommt Freitag wieder abgeben dran.")
    assert evidence.best_sentence(Task("Abgeben bis Freitag", "bis Freitag abgeben")) is None


def test_numbers_nobody_said_are_removed():
    answer = overview("Es geht um ATP. Das war 1997 neu.", ["Es gibt 38 ATP.", "Es gibt 45 ATP."])
    result = summarise(FakeModel(answer, tasks()), lesson())
    assert result["summary"] == "Es geht um ATP."
    assert result["key_points"] == ["Es gibt 38 ATP."]


def test_summary_without_any_true_sentence_is_an_error():
    with pytest.raises(InsightsError, match="did not match the note"):
        summarise(FakeModel(overview("Das war 1997."), tasks()), lesson())


def test_spoken_numbers_count_as_digits():
    evidence = evidence_of("Es waren siebenunddreißig Grad und zwanzig Leute.")
    assert evidence.supports_numbers("37 Grad, 20 Leute, 5 Kolben")
    assert not evidence.supports_numbers("38 Grad")


def test_hidden_speakers_are_not_shown_to_the_model():
    note = lesson(speakers=[speaker(1), speaker(2), speaker(3, "Störer", hidden=True)])
    note["segments"] += [segment(9, 103, "Streng geheim."), segment(10, 102, "Verstanden.")]
    model = FakeModel(overview(), tasks())
    summarise(model, note)
    for question in model.questions:
        assert "geheim" not in question and "Störer" not in question
        assert "Stimme 1: Guten Morgen" in question
        assert "Stimme 2: Verstanden." in question


@pytest.mark.parametrize(
    ("language", "expected"), [("de", "auf Deutsch"), ("en", "in English"), ("fr-FR", "in French")]
)
def test_answers_are_wanted_in_the_language_of_the_note(language, expected):
    model = FakeModel(overview(), tasks())
    summarise(model, lesson(language=language))
    assert all(expected in question for question in model.questions)


def test_long_lectures_are_read_in_parts_and_combined():
    count = WORDS_PER_PART * 2 // 9
    texts = ["In diesem Satz stehen genau acht ganz normale Wörter."] * count + [LESSON[1]]
    model = FakeModel(
        overview("Teil eins.", ["Punkt A"]),
        tasks(),
        overview("Teil zwei."),
        tasks(),
        overview("Teil drei."),
        tasks(("Seite 84", HOMEWORK)),
        overview("Alles zusammen."),
    )
    steps = []
    result = summarise(model, lesson(*texts), steps.append)
    assert (result["summary"], [task["text"] for task in result["tasks"]]) == ("Alles zusammen.", [HOMEWORK])
    assert len(steps) == 10 and steps == sorted(steps)
    readings, combining = model.questions[0:6:2], model.questions[6]
    assert sum(reading.count("genau acht ganz normale") for reading in readings) == count
    assert "1. Teil eins.\n- Punkt A\n\n2. Teil zwei." in combining


def test_unusable_answer_is_asked_again_once():
    model = FakeModel("Gerne! Hier ist die Zusammenfassung.", overview(), "Keine.", tasks())
    assert summarise(model, lesson())["summary"] == "Es geht um Zellatmung."
    assert "it contains no JSON object" in model.questions[1]
    assert "it contains no JSON object" in model.questions[3]


def test_model_that_repeats_itself_until_it_is_cut_off_is_asked_again():
    endless = '{"summary": "' + "Seite 84 ist zu bearbeiten. " * 200
    model = FakeModel(endless, overview("Gut. Gut. Schluss."), tasks())
    assert summarise(model, lesson())["summary"] == "Gut. Schluss."
    assert 'the field "key_points" is missing' in model.questions[1]


def test_two_unusable_answers_are_an_error_and_free_the_model():
    model = FakeModel("Nein.", '{"key_points": []}')
    with pytest.raises(InsightsError, match='Fake 1B gave no usable answer twice: the field "summary"'):
        summarise(model, lesson())
    assert model.loaded == 0


def test_too_little_speech_never_loads_the_model():
    model = FakeModel()
    with pytest.raises(InsightsError, match="too little speech"):
        summarise(model, lesson("Hallo zusammen."))
    assert model.questions == []


@pytest.mark.parametrize(
    "raw",
    [
        '{"summary": "Gut.", "key_points": ["a", "b"], "topics": []}',
        '```json\n{"summary": "Gut.", "key_points": ["a", "b"]}\n```\nViel Erfolg!',
        '<think>{"summary": "Falsch."}</think>\n{"summary": "Gut.", "key_points": ["a", "b"]}',
        '{"summary": "Gut.", "key_points": ["a", "b",], }',
        '{"summary": "Gut.",\n"key_points": ["a",\n"b"]\n"topics": []}',
        '{"summary": "**Gut.**", "key_points": ["- a", "2. b"',
        '{"summary": "Gut.", "key_points": [{"text": "a"}, "b", "b", ""], "topics": null}',
        '{"summary": ["Gut."], "key_points": ["a", "b"]} {"summary": "Noch eine."}',
    ],
)
def test_common_mistakes_are_repaired(raw):
    parsed = parse_overview(raw)
    assert parsed.summary == "Gut."
    assert parsed.key_points == ("a", "b")


def test_german_quotes_closed_with_a_straight_one():
    parsed = parse_overview('{"summary": "Er sagte „Hallo" und ging.", "key_points": ["Ein „Wort"", "b"]}')
    assert parsed.summary == "Er sagte „Hallo“ und ging."
    assert parsed.key_points == ("Ein „Wort“", "b")


def test_dashes_are_written_plainly():
    parsed = parse_overview('{"summary": "Es sind 30–32 ATP – ungefähr.", "key_points": ["a"]}')
    assert parsed.summary == "Es sind 30-32 ATP, ungefähr."


def test_task_list_cut_off_in_the_middle_keeps_what_was_complete():
    raw = '{"tasks": [{"quote": "Lest Seite 5.", "task": "Seite 5"}, {"quote": "Bringt bitte'
    assert parse_tasks(raw) == (Task("Seite 5", "Lest Seite 5."),)


@pytest.mark.parametrize(
    "raw",
    ["", "Kein JSON.", "[]", '{"summary": ""}', '{"summary": 3}', '{"summary": "a"}', "{kaputt}"],
)
def test_unusable_overviews_are_refused(raw):
    with pytest.raises(AnswerError):
        parse_overview(raw)


@pytest.mark.parametrize("raw", ["Nichts.", '{"tasks": "keine"}', '{"summary": "a"}'])
def test_unusable_task_lists_are_refused(raw):
    with pytest.raises(AnswerError):
        parse_tasks(raw)
