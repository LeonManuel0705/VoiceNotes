from __future__ import annotations

import unicodedata
from functools import cache
from importlib.resources import files
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate

from .document import Document

REGULAR, SEMIBOLD = "Inter-Regular", "Inter-SemiBold"
INK, QUIET = HexColor("#1B1B1F"), HexColor("#6E6E76")
PAGE_MARGIN = 23 * mm
MARGIN_COLUMN = 21 * mm
BULLET_INDENT = 5 * mm
FOOTER_HEIGHT = 13 * mm
PICTOGRAMS = {"So", "Sk", "Cf", "Mn", "Me", "Co", "Cn"}


def render_pdf(document: Document) -> bytes:
    _register_fonts()
    target = BytesIO()
    template = SimpleDocTemplate(
        target,
        pagesize=A4,
        leftMargin=PAGE_MARGIN - 6,
        rightMargin=PAGE_MARGIN - 6,
        topMargin=PAGE_MARGIN - 6,
        bottomMargin=PAGE_MARGIN - 6,
        title=document.title,
        author="",
        creator="VoiceNotes",
        lang=document.labels.code,
    )

    class NumberedCanvas(Canvas):
        def __init__(self, *args: object, **options: object) -> None:
            super().__init__(*args, **options)
            self._pages: list[dict] = []

        def showPage(self) -> None:
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self) -> None:
            for number, page in enumerate(self._pages, start=1):
                self.__dict__.update(page)
                _draw_footer(self, document, number, len(self._pages))
                super().showPage()
            super().save()

    template.build(build_story(document), canvasmaker=NumberedCanvas)
    return target.getvalue()


def build_story(document: Document) -> list[Flowable]:
    _register_fonts()
    styles = _styles()
    story: list[Flowable] = [_paragraph(document.title, styles["title"])]
    story += [_paragraph(value, styles["details"], name) for name, value in document.details]
    if document.summary:
        story.append(_paragraph(document.labels.summary, styles["heading"]))
        story += [_paragraph(line, styles["body"]) for line in document.summary.split("\n") if line.strip()]
    if document.key_points:
        story.append(_paragraph(document.labels.key_points, styles["heading"]))
        story += [_paragraph(point, styles["bullet"], "•") for point in document.key_points]
    if document.tasks:
        story.append(_paragraph(document.labels.tasks, styles["heading"]))
        story += [_paragraph(task.text, styles["passage"], task.clock) for task in document.tasks]
    if document.passages:
        story.append(_paragraph(document.labels.transcript, styles["heading"]))
    for passage in document.passages:
        if passage.speaker:
            story.append(_paragraph(passage.speaker, styles["speaker"]))
        story.append(_paragraph(passage.text, styles["passage"], passage.clock))
    return story


def _paragraph(text: str, style: ParagraphStyle, margin: str | None = None) -> Paragraph:
    markup = escape(_drawable(text, style.fontName)).replace("\n", "<br/>")
    return Paragraph(markup, style, bulletText=margin)


def _drawable(text: str, font: str) -> str:
    known = pdfmetrics.getFont(font).face.charToGlyph
    return "".join(
        character
        for character in text
        if character == "\n" or ord(character) in known or unicodedata.category(character) not in PICTOGRAMS
    )


def _draw_footer(canvas: Canvas, document: Document, number: int, total: int) -> None:
    label = document.labels.page.format(number, total)
    width = A4[0] - 2 * PAGE_MARGIN
    canvas.saveState()
    canvas.setFont(REGULAR, 8)
    canvas.setFillColor(QUIET)
    canvas.drawRightString(PAGE_MARGIN + width, FOOTER_HEIGHT, label)
    if number > 1:
        room = width - pdfmetrics.stringWidth(label, REGULAR, 8) - 8 * mm
        canvas.drawString(PAGE_MARGIN, FOOTER_HEIGHT, _shorten(_drawable(document.title, REGULAR), room))
    canvas.restoreState()


def _shorten(text: str, room: float) -> str:
    if pdfmetrics.stringWidth(text, REGULAR, 8) <= room:
        return text
    while text and pdfmetrics.stringWidth(text + "…", REGULAR, 8) > room:
        text = text[:-1]
    return text.rstrip() + "…"


@cache
def _register_fonts() -> None:
    folder = files(__package__) / "fonts"
    for name in (REGULAR, SEMIBOLD):
        pdfmetrics.registerFont(TTFont(name, BytesIO((folder / f"{name}.ttf").read_bytes())))


@cache
def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle(
        "base",
        fontName=REGULAR,
        fontSize=10,
        leading=15,
        textColor=INK,
        leftIndent=MARGIN_COLUMN,
        spaceAfter=6,
        allowWidows=0,
        allowOrphans=0,
        splitLongWords=1,
        bulletFontName=REGULAR,
        bulletFontSize=8,
        bulletColor=QUIET,
        bulletIndent=0,
    )
    strong = {"fontName": SEMIBOLD, "keepWithNext": 1}
    return {
        "title": ParagraphStyle("title", base, fontName=SEMIBOLD, fontSize=20, leading=25, spaceAfter=10),
        "details": ParagraphStyle("details", base, fontSize=9, leading=13.5, spaceAfter=1),
        "heading": ParagraphStyle(
            "heading", base, **strong, fontSize=13, leading=17, spaceBefore=20, spaceAfter=6
        ),
        "body": base,
        "bullet": ParagraphStyle(
            "bullet",
            base,
            leftIndent=MARGIN_COLUMN + BULLET_INDENT,
            bulletIndent=MARGIN_COLUMN,
            bulletFontSize=10,
            spaceAfter=3,
        ),
        "speaker": ParagraphStyle("speaker", base, **strong, spaceBefore=8, spaceAfter=2),
        "passage": base,
    }
