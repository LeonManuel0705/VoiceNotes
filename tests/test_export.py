import json
import re
from io import BytesIO
from zipfile import ZipFile

import pytest
from docx import Document as open_word
from reportlab.platypus import Paragraph

from voicenotes.export import FORMATS, ExportError, render
from voicenotes.export.document import build_document, paragraphs
from voicenotes.export.filenames import safe_name
from voicenotes.export.pdf import build_story
from voicenotes.export.plain import escape_markdown

TEXT_FORMATS = ["md", "txt", "srt", "vtt", "json"]


def segment(number, speaker_id, text, start=None):
    start = number * 10.0 if start is None else start
    tokens = text.split()
    words = [[start + 0.5 * index, start + 0.5 * index + 0.4, token] for index, token in enumerate(tokens)]
    end = words[-1][1] if words else start
    return {
        "id": number,
        "start": start,
        "end": end,
        "speaker_id": speaker_id,
        "text": text,
        "original": text,
        "edited": False,
        "confidence": 0.9,
        "words": words,
    }


def speaker(number, label=None, hidden=False):
    return {
        "id": number + 100,
        "position": number,
        "label": label,
        "voice_id": None,
        "color": 0,
        "hidden": hidden,
        "seconds": 75.0 * number,
    }


def make_note(**changes):
    note = {
        "id": 1,
        "title": "Physik: Größen & Einheiten",
        "folder_id": None,
        "status": "ready",
        "source": "microphone",
        "language": "de",
        "engine": "demo",
        "duration": 4980.0,
        "has_audio": True,
        "error": None,
        "created_at": "2026-03-02T08:05:00+00:00",
        "updated_at": "2026-03-02T09:00:00+00:00",
        "tags": ["Physik"],
        "speakers": [speaker(1, "Frau Übel"), speaker(2), speaker(3, "Störer", hidden=True)],
        "preview": "Guten Morgen",
        "signature": [[103, 0.4]],
        "segments": [
            segment(1, 101, "Guten Morgen zusammen."),
            segment(2, 101, "Die Kraft misst man in Newton."),
            segment(3, 103, "Geheimes Gerede hinten."),
            segment(4, 102, "Und die Masse?"),
            segment(5, None, "Ein Zwischenruf."),
        ],
        "insights": {
            "summary": "Es ging um Größen.",
            "key_points": ["Kraft in Newton"],
            "tasks": [{"text": "Seite 12 lesen", "segment_id": 2, "start": 21.5}],
            "topics": ["Kraft", "Masse"],
            "model": "demo",
            "created_at": "2026-03-02T09:00:00+00:00",
        },
    }
    return note | changes


def word_text(data):
    return [paragraph.text for paragraph in open_word(BytesIO(data)).paragraphs]


def pdf_text(note):
    story = build_story(build_document(note))
    return [item.getPlainText() for item in story if isinstance(item, Paragraph)]


def exported_text(note, format, **options):
    data, _, _ = render(note, format, **options)
    return "\n".join(word_text(data)) if format == "docx" else data.decode()


@pytest.mark.parametrize("format", FORMATS)
def test_every_format_has_a_type_and_a_file_name(format):
    data, mimetype, name = render(make_note(), format)
    assert data and "/" in mimetype
    assert name == f"Physik Größen & Einheiten.{format}"


def test_unknown_format_is_refused():
    with pytest.raises(ExportError, match="odt"):
        render(make_note(), "odt")


@pytest.mark.parametrize("format", ["docx", *TEXT_FORMATS])
def test_hidden_speakers_are_left_out_unless_asked_for(format):
    assert "Newton" in exported_text(make_note(), format)
    for secret in ("Geheimes", "Störer", "103", "Zwischenruf"):
        assert secret not in exported_text(make_note(), format)
    for secret in ("Geheimes", "Zwischenruf"):
        assert secret in exported_text(make_note(), format, include_hidden=True)


@pytest.mark.parametrize("others", [[], [speaker(2)]])
@pytest.mark.parametrize(("language", "unknown"), [("de", "Unbekannt"), ("en", "Unknown")])
def test_words_of_nobody_known_never_stand_under_the_name_before(others, language, unknown):
    note = make_note(
        language=language,
        speakers=[speaker(1, "Frau Übel"), *others],
        segments=[segment(1, 101, "Guten Morgen."), segment(2, None, "Zellteilung."), segment(3, 101, "Ja.")],
    )
    assert [(passage.speaker, passage.text) for passage in build_document(note).passages] == [
        ("Frau Übel", "Guten Morgen."),
        (unknown, "Zellteilung."),
        ("Frau Übel", "Ja."),
    ]


def test_a_text_without_any_voices_names_nobody():
    note = make_note(speakers=[], segments=[segment(1, None, "Guten Morgen."), segment(2, None, "Ja.")])
    assert {passage.speaker for passage in build_document(note).passages} == {None}
    assert "Stimmen" not in exported_text(note, "txt")


def test_tasks_show_when_they_were_announced():
    assert "\n- [0:21] Seite 12 lesen\n" in exported_text(make_note(), "txt")
    assert "\n- [ ] `0:21` Seite 12 lesen\n" in exported_text(make_note(), "md")
    story = build_story(build_document(make_note()))
    assert [item.bulletText for item in story if item.getPlainText() == "Seite 12 lesen"] == ["0:21"]


@pytest.mark.parametrize("format", ["docx", *TEXT_FORMATS])
@pytest.mark.parametrize("segment_id", [3, None])
def test_tasks_of_hidden_speakers_are_left_out(format, segment_id):
    note = make_note()
    note["insights"]["tasks"].append({"text": "Ohrstöpsel kaufen", "segment_id": segment_id, "start": 30.5})
    assert "Ohrstöpsel" not in exported_text(note, format)
    if format not in ("srt", "vtt"):
        assert "Ohrstöpsel" in exported_text(note, format, include_hidden=True)


@pytest.mark.parametrize("format", ["docx", "md", "txt"])
def test_documents_name_unnamed_voices_in_the_language_of_the_note(format):
    german = exported_text(make_note(), format)
    assert "Stimme 2" in german and "Frau Übel" in german and "Zusammenfassung" in german
    english = exported_text(make_note(language="en"), format)
    assert "Voice 2" in english and "Summary" in english and "Key points" in english


def test_word_document_reads_in_order():
    data, _, _ = render(make_note(), "docx")
    lines = word_text(data)
    assert lines[0] == "Physik: Größen & Einheiten"
    assert re.fullmatch(r"Datum\t2\. März 2026, \d\d:05 Uhr", lines[1])
    assert lines[2:] == [
        "Dauer\t1 Std. 23 Min.",
        "Stimmen\tFrau Übel (1 Min.), Stimme 2 (2 Min.)",
        "Themen\tKraft, Masse",
        "Zusammenfassung",
        "Es ging um Größen.",
        "Wichtigste Punkte",
        "Kraft in Newton",
        "Aufgaben",
        "0:21\tSeite 12 lesen",
        "Mitschrift",
        "Frau Übel",
        "0:10\tGuten Morgen zusammen.",
        "0:20\tDie Kraft misst man in Newton.",
        "Stimme 2",
        "0:40\tUnd die Masse?",
    ]


def test_word_document_uses_styles_and_no_fixed_colours():
    data, _, _ = render(make_note(), "docx")
    with ZipFile(BytesIO(data)) as archive:
        body = archive.read("word/document.xml").decode()
        footer = archive.read("word/footer1.xml").decode()
    assert "w:color" not in body and "w:shd" not in body
    assert "PAGE" in footer and "NUMPAGES" in footer
    file = open_word(BytesIO(data))
    used = {paragraph.style.name for paragraph in file.paragraphs}
    assert used == {
        "Title",
        "Details",
        "Heading 1",
        "Body Text",
        "List Bullet",
        "Speaker",
        "Passage",
    }
    for name in used | {"Normal", "Margin Note", "Footer"}:
        xml = file.styles[name].element.xml
        assert "<w:color" not in xml and "Theme=" not in xml
    assert file.core_properties.title == "Physik: Größen & Einheiten"
    assert file.core_properties.author == ""


def test_pdf_embeds_its_font_and_numbers_its_pages():
    long = make_note(
        segments=[segment(index, 101, "Ein Satz mit Umlauten äöüß. " * 12) for index in range(60)]
    )
    data, _, _ = render(long, "pdf")
    assert data.startswith(b"%PDF")
    assert len(re.findall(rb"/Type /Page\b", data)) > 5
    assert data.count(b"/FontFile2") == 2


def test_pdf_has_the_same_content_as_the_word_document():
    note = make_note(segments=[segment(1, 101, "Größer & <b>kleiner</b>"), segment(2, 102, "Ja.")])
    text = pdf_text(note)
    assert "Größer & <b>kleiner</b>" in text
    assert text[-4:] == ["Frau Übel", "Größer & <b>kleiner</b>", "Stimme 2", "Ja."]


@pytest.mark.parametrize("format", FORMATS)
def test_hostile_text_does_not_break_any_format(format):
    nasty = 'a & b < c > d </para> <font color="red"> ]]> \x00\x08\uffff --> # * _ ` &amp; 🧬 \u2028 ﷽'
    tasks = [{"text": text, "segment_id": 1, "start": 10.0} for text in (nasty, "")]
    note = make_note(
        title=nasty,
        speakers=[speaker(1, nasty), speaker(2, nasty)],
        segments=[segment(1, 101, nasty), segment(2, 102, "")],
        insights={"summary": nasty, "key_points": [nasty], "tasks": tasks, "topics": [nasty], "model": "x"},
    )
    data, _, name = render(note, format)
    assert data
    assert not set(name) & set('/\\:*?"<>|\x00\n')


@pytest.mark.parametrize("format", FORMATS)
def test_empty_note(format):
    note = make_note(speakers=[], segments=[], insights=None, language=None, duration=None, title=" ")
    data, _, name = render(note, format)
    assert name == f"Note.{format}"
    assert data or format == "srt"


def test_single_unnamed_voice_is_not_mentioned():
    note = make_note(speakers=[speaker(1)], segments=[segment(1, 101, "Hallo.")])
    assert "Stimme" not in exported_text(note, "txt")
    named = make_note(speakers=[speaker(1, "Leon")], segments=[segment(1, 101, "Hallo.")])
    assert exported_text(named, "txt").count("Leon") == 1


def test_json_keeps_the_note_shape():
    note = json.loads(exported_text(make_note(), "json"))
    assert [item["id"] for item in note["segments"]] == [1, 2, 4]
    assert note["insights"]["tasks"] == [{"text": "Seite 12 lesen", "segment_id": 2, "start": 21.5}]
    assert "preview" not in note and "signature" not in note


@pytest.mark.parametrize(
    ("raw", "escaped"),
    [
        ("*wichtig* und _so_ [x](y) `c`", r"\*wichtig\* und \_so\_ \[x\](y) \`c\`"),
        ("3. Mai\n- Punkt\n# Titel", "3\\. Mai\n\\- Punkt\n\\# Titel"),
        ("Am 3. Mai, 5 - 3 = 2 #1", "Am 3. Mai, 5 - 3 = 2 #1"),
        ("https://a.de/b_c?d=e_f und d_e", r"https://a.de/b_c?d=e_f und d\_e"),
        ("a &lt; b & c", r"a \&lt; b & c"),
        ("<script>", r"\<script\>"),
    ],
)
def test_markdown_escaping(raw, escaped):
    assert escape_markdown(raw) == escaped


@pytest.mark.parametrize(
    ("title", "name"),
    [
        ("Bio: Zellen / Teil 2", "Bio Zellen Teil 2"),
        ("Mathe 12/11/2026 um 7:45", "Mathe 12-11-2026 um 7-45"),
        ("../../etc/passwd", "etc passwd"),
        ("CON", "CON Notiz"),
        ("  ...  ", "Notiz"),
        ("Was? \n <Wie>", "Was Wie"),
        ("A\u0308pfel", "Äpfel"),
    ],
)
def test_file_names(title, name):
    assert safe_name(title, "Notiz") == name


def test_long_file_names_are_shortened():
    assert len(safe_name("ä" * 400, "Notiz").encode()) <= 120


def test_sentences_of_one_turn_form_a_paragraph():
    said = [
        segment(1, 101, "Guten Morgen.", 0.0),
        segment(2, 101, "Setzt euch bitte.", 2.0),
        segment(3, 101, "Nach einer Pause geht es weiter.", 20.0),
        segment(4, 102, "Welche Seite?", 24.0),
        segment(5, 101, "Seite 12.", 26.0),
    ]
    assert [[part["id"] for part in paragraph] for paragraph in paragraphs(said)] == [[1, 2], [3], [4], [5]]
    text = exported_text(make_note(segments=said), "txt")
    assert "Guten Morgen. Setzt euch bitte." in text


def test_a_long_talk_is_split_into_paragraphs():
    talk = [segment(number, 101, "Eins zwei drei vier.", number * 2.5) for number in range(60)]
    lengths = [paragraph[-1]["end"] - paragraph[0]["start"] for paragraph in paragraphs(talk)]
    assert len(lengths) == 3 and max(lengths) < 65
    assert sum(len(paragraph) for paragraph in paragraphs(talk)) == 60


def test_notes_without_times_get_paragraphs_too():
    old = [
        {**segment(number, 101, "Ein Satz."), "start": 0.0, "end": 0.0, "words": []} for number in range(20)
    ]
    assert [len(paragraph) for paragraph in paragraphs(old)] == [8, 8, 4]
