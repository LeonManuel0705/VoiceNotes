from __future__ import annotations

from dataclasses import dataclass

from ..text.cleanup import base_language

LANGUAGES = {
    "bg": "Bulgarian",
    "cs": "Czech",
    "da": "Danish",
    "el": "Greek",
    "en": "English",
    "es": "Spanish",
    "et": "Estonian",
    "fi": "Finnish",
    "fr": "French",
    "hr": "Croatian",
    "hu": "Hungarian",
    "it": "Italian",
    "lt": "Lithuanian",
    "lv": "Latvian",
    "mt": "Maltese",
    "nl": "Dutch",
    "pl": "Polish",
    "pt": "Portuguese",
    "ro": "Romanian",
    "ru": "Russian",
    "sk": "Slovak",
    "sl": "Slovenian",
    "sv": "Swedish",
    "uk": "Ukrainian",
}


@dataclass(frozen=True, slots=True)
class Prompts:
    system: str
    overview: str
    tasks: str
    combine: str
    retry: str
    judge_system: str
    judge: str


GERMAN = Prompts(
    system=(
        "Du fasst Mitschriften von Unterricht und Vorlesungen für Schüler und Studierende zusammen. "
        "Du schreibst nur, was in der Mitschrift steht, und erfindest nichts. "
        "Du antwortest auf Deutsch und nur mit einem JSON-Objekt."
    ),
    overview="""Mitschrift:

{transcript}

Ende der Mitschrift. Antworte mit einem JSON-Objekt mit genau diesen drei Feldern:

"summary": ein Text aus drei bis fünf Sätzen, der den Inhalt erklärt.
"key_points": eine Liste mit vier bis acht Sätzen zum Lernen, jeder mit einer konkreten Aussage zum Fach.
"topics": eine Liste mit zwei bis fünf Schlagwörtern zum Fach.""",
    tasks="""Mitschrift:

{transcript}

Ende der Mitschrift. Geh sie von Anfang bis Ende durch und suche alles, was nach der Stunde noch zu tun \
ist: Hausaufgaben, Abgaben, Prüfungen mit ihrem Termin und Dinge, die mitgebracht werden sollen. \
Antworte mit einem JSON-Objekt in dieser Form:

{{"tasks": [{{"quote": "der Satz, in dem es gesagt wird, wörtlich kopiert", \
"task": "kurz und vollständig, was bis wann zu tun ist, mit Datum und Seitenzahl"}}]}}

Was schon in der Stunde erledigt wurde oder weggelassen werden darf, gehört nicht hinein. \
Wurde nichts aufgegeben, antworte mit {{"tasks": []}}.""",
    combine="""Das sind Zusammenfassungen der aufeinanderfolgenden Teile einer Stunde:

{transcript}

Fasse sie zu einem Ganzen zusammen. Antworte mit einem JSON-Objekt mit genau diesen drei Feldern:

"summary": ein Text aus vier bis sechs Sätzen, der den Inhalt der ganzen Stunde erklärt.
"key_points": eine Liste mit fünf bis neun Sätzen zum Lernen, die wichtigsten aus allen Teilen.
"topics": eine Liste mit zwei bis fünf Schlagwörtern zum Fach.""",
    retry="Deine letzte Antwort war nicht brauchbar: {problem}. Antworte nur mit dem JSON-Objekt.",
    judge_system=(
        "Du prüfst einzelne Sätze aus einer Unterrichtsstunde. Du antwortest nur mit einem JSON-Objekt."
    ),
    judge="""Ausschnitt aus einer Unterrichtsstunde:

{context}

Beurteile nur diesen einen Satz daraus:
{sentence}

"who": Wer soll etwas tun? "students" (die Schüler, die angesprochen werden), "teacher", \
"others" (eine andere Klasse, frühere Schüler, Dritte) oder "nobody"
"when": "home" (selbst nach der Stunde oder zur nächsten Stunde), \
"bring" (zu einem späteren Termin mitbringen, dabeihaben oder anziehen), "now" (jetzt in dieser Stunde), \
"together" (gemeinsam in einer späteren Stunde), "exam" (Termin einer Prüfung) oder "past"
"valid": "yes" oder "no" (gestrichen, erlassen, freiwillig oder noch offen)

Beispiele:
Lest bis Montag Seite 12. {{"who": "students", "when": "home", "valid": "yes"}}
Am Mittwoch basteln wir, bringt dafür bitte alle Kleber mit. \
{{"who": "students", "when": "bring", "valid": "yes"}}
Ich bringe euch dafür Papier mit. {{"who": "teacher", "when": "bring", "valid": "yes"}}
Schlagt bitte Seite 12 auf. {{"who": "students", "when": "now", "valid": "yes"}}
Am Dienstag experimentieren wir wieder. {{"who": "students", "when": "together", "valid": "yes"}}
Aufgabe 7 lassen wir weg. {{"who": "students", "when": "home", "valid": "no"}}
Die 10b schreibt bis morgen einen Aufsatz. {{"who": "others", "when": "home", "valid": "yes"}}
Den Test schreiben wir am 8. Juni. {{"who": "students", "when": "exam", "valid": "yes"}}
Napoleon verlor 1815. {{"who": "nobody", "when": "past", "valid": "no"}}

Antworte nur mit dem JSON-Objekt für diesen Satz: {sentence}""",
)

ENGLISH = Prompts(
    system=(
        "You summarise transcripts of lessons and lectures for students. "
        "You only write what the transcript says and never invent anything. "
        "You answer in {language} and only with one JSON object."
    ),
    overview="""Transcript:

{transcript}

End of the transcript. Answer with one JSON object with exactly these three fields, all texts in {language}:

"summary": a text of three to five sentences that explains the content.
"key_points": a list of four to eight sentences to learn, each with one concrete statement about the subject.
"topics": a list of two to five keywords about the subject.""",
    tasks="""Transcript:

{transcript}

End of the transcript. Go through it from start to end and find everything still to be done after the \
lesson: homework, hand-ins, exams with their date and things to bring. \
Answer with one JSON object in this form, with the task in {language}:

{{"tasks": [{{"quote": "the sentence that says it, copied word for word", \
"task": "briefly and completely what to do by when, with dates and page numbers"}}]}}

Leave out what was already done during the lesson or may be skipped. \
If nothing was assigned, answer {{"tasks": []}}.""",
    combine="""These are summaries of the consecutive parts of one lesson:

{transcript}

Combine them into one. Answer with one JSON object with exactly these three fields, all texts in {language}:

"summary": a text of four to six sentences that explains the content of the whole lesson.
"key_points": a list of five to nine sentences to learn, the most important ones from all parts.
"topics": a list of two to five keywords about the subject.""",
    retry="Your last answer could not be used: {problem}. Answer only with the JSON object.",
    judge_system="You check single sentences from a lesson. You answer only with one JSON object.",
    judge="""Part of a lesson:

{context}

Judge only this one sentence from it:
{sentence}

"who": Who has to do something? "students" (the ones spoken to), "teacher", \
"others" (another class, earlier students, somebody else) or "nobody"
"when": "home" (by themselves after the lesson or for the next one), \
"bring" (bring along, have with them or wear on a later day), "now" (during this lesson), \
"together" (jointly in a later lesson), "exam" (the date of an exam) or "past"
"valid": "yes" or "no" (cancelled, waived, voluntary or undecided)

Examples:
Read page 12 by Monday. {{"who": "students", "when": "home", "valid": "yes"}}
We will do crafts on Wednesday, so everybody please bring some glue. \
{{"who": "students", "when": "bring", "valid": "yes"}}
I will bring the paper for it. {{"who": "teacher", "when": "bring", "valid": "yes"}}
Please open page 12. {{"who": "students", "when": "now", "valid": "yes"}}
On Tuesday we will do experiments again. {{"who": "students", "when": "together", "valid": "yes"}}
Leave out question 7. {{"who": "students", "when": "home", "valid": "no"}}
Class 10b has to write an essay by tomorrow. {{"who": "others", "when": "home", "valid": "yes"}}
The test is on the 8th of June. {{"who": "students", "when": "exam", "valid": "yes"}}
Napoleon lost in 1815. {{"who": "nobody", "when": "past", "valid": "no"}}

Answer only with the JSON object for this sentence: {sentence}""",
)


def prompts_for(language: str | None) -> tuple[Prompts, str]:
    code = base_language(language)
    if code == "de":
        return GERMAN, "Deutsch"
    return ENGLISH, LANGUAGES.get(code, "the language of the transcript")
