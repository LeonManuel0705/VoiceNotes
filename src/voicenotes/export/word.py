from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO

from docx import Document as new_word_file
from docx.document import Document as WordFile
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Length, Pt
from docx.styles.style import CharacterStyle
from docx.text.paragraph import Paragraph

from .document import Document

FONT = "Arial"
WORD_VERSION = "15"
PAGE_WIDTH, PAGE_HEIGHT, PAGE_MARGIN = Cm(21), Cm(29.7), Cm(2.3)
MARGIN_COLUMN = Cm(2.1)
BULLET_INDENT = Cm(0.55)
TEXT_WIDTH = Length(PAGE_WIDTH - 2 * PAGE_MARGIN)
THEME_FONTS = ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme")


def render_word(document: Document, created: str) -> bytes:
    file = new_word_file()
    _set_up_page(file)
    _set_up_styles(file, document.labels.code)
    _set_properties(file, document, created)
    _write_footer(file, document)

    file.add_paragraph(document.title, "Title")
    for name, value in document.details:
        _add_with_margin(file, name, value, "Details")
    if document.summary:
        file.add_heading(document.labels.summary)
        for line in filter(None, map(str.strip, document.summary.split("\n"))):
            file.add_paragraph(line, "Body Text")
    if document.key_points:
        file.add_heading(document.labels.key_points)
        for point in document.key_points:
            file.add_paragraph(point, "List Bullet")
    if document.tasks:
        file.add_heading(document.labels.tasks)
        for task in document.tasks:
            _add_with_margin(file, task.clock, task.text, "Passage")
    if document.passages:
        file.add_heading(document.labels.transcript)
    for passage in document.passages:
        if passage.speaker:
            file.add_paragraph(passage.speaker, "Speaker").paragraph_format.keep_with_next = True
        _add_with_margin(file, passage.clock, passage.text, "Passage")

    target = BytesIO()
    file.save(target)
    return target.getvalue()


def _add_with_margin(file: WordFile, margin: str, text: str, style: str) -> None:
    paragraph = file.add_paragraph(style=style)
    paragraph.add_run(margin, "Margin Note")
    paragraph.add_run(f"\t{text}")


def _set_up_page(file: WordFile) -> None:
    section = file.sections[0]
    section.page_width, section.page_height = PAGE_WIDTH, PAGE_HEIGHT
    section.left_margin = section.right_margin = PAGE_MARGIN
    section.top_margin = section.bottom_margin = PAGE_MARGIN
    section.footer_distance = Cm(1.1)
    for setting in file.settings.element.iter(qn("w:compatSetting")):
        if setting.get(qn("w:name")) == "compatibilityMode":
            setting.set(qn("w:val"), WORD_VERSION)


def _set_up_styles(file: WordFile, language: str) -> None:
    styles = file.styles
    for tag in styles.element.iter(qn("w:lang")):
        tag.set(qn("w:val"), language)
    for name, base in (("Details", "Normal"), ("Speaker", "Normal"), ("Passage", "Normal")):
        styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH).base_style = styles[base]
    styles.add_style("Margin Note", WD_STYLE_TYPE.CHARACTER)

    for name, size, bold, before, after in (
        ("Normal", 10.5, False, 0, 6),
        ("Title", 22, True, 0, 10),
        ("Heading 1", 14, True, 20, 6),
        ("Body Text", 10.5, False, 0, 6),
        ("List Bullet", 10.5, False, 0, 3),
        ("Details", 9.5, False, 0, 1),
        ("Speaker", 10.5, True, 10, 2),
        ("Passage", 10.5, False, 0, 6),
        ("Footer", 8.5, False, 0, 0),
    ):
        style = styles[name]
        _set_font(style, size, bold)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.widow_control = True
        if name not in ("Normal", "Footer"):
            style.paragraph_format.left_indent = MARGIN_COLUMN
    _set_font(styles["Margin Note"], 8.5, False)

    for border in list(styles["Title"].element.iter(qn("w:pBdr"))):
        border.getparent().remove(border)
    for name in ("Details", "Passage"):
        styles[name].paragraph_format.first_line_indent = Length(-MARGIN_COLUMN)
        styles[name].paragraph_format.tab_stops.add_tab_stop(MARGIN_COLUMN)
    styles["Speaker"].paragraph_format.keep_with_next = True
    styles["List Bullet"].paragraph_format.left_indent = Length(MARGIN_COLUMN + BULLET_INDENT)
    styles["List Bullet"].paragraph_format.first_line_indent = Length(-BULLET_INDENT)


def _set_font(style: CharacterStyle, size: float, bold: bool) -> None:
    style.font.name = FONT
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = None
    fonts = style.element.rPr.rFonts
    for attribute in THEME_FONTS:
        fonts.attrib.pop(qn(f"w:{attribute}"), None)


def _set_properties(file: WordFile, document: Document, created: str) -> None:
    properties = file.core_properties
    properties.title = document.title[:255]
    properties.language = document.labels.code
    properties.author = properties.comments = properties.last_modified_by = ""
    properties.created = datetime.fromisoformat(created).astimezone(UTC).replace(tzinfo=None)
    properties.modified = datetime.now(UTC).replace(tzinfo=None)


def _write_footer(file: WordFile, document: Document) -> None:
    footer = file.sections[0].footer.paragraphs[0]
    stops = file.styles["Footer"].paragraph_format.tab_stops
    stops.clear_all()
    stops.add_tab_stop(TEXT_WIDTH, WD_TAB_ALIGNMENT.RIGHT)
    before, between, after = document.labels.page.split("{}")
    footer.add_run(f"{document.title}\t{before}")
    _add_field(footer, "PAGE")
    footer.add_run(between)
    _add_field(footer, "NUMPAGES")
    footer.add_run(after)


def _add_field(paragraph: Paragraph, name: str) -> None:
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), name)
    paragraph._p.append(field)
    run = paragraph.add_run("1")
    field.append(run._r)
