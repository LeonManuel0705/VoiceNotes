from __future__ import annotations

import re

from .document import Document

MARKDOWN_SPECIAL = re.compile(r"([\\`*_\[\]<>|~$])")
MARKDOWN_LINE_START = re.compile(r"(?m)^(\s*)([#+=-]|\d+(?=[.)]))")
MARKDOWN_ENTITY = re.compile(r"&(?=#?\w+;)")
WEB_ADDRESS = re.compile(r"(https?://[\w\-./?=&%#:+,;~@]*[\w/])")


def render_text(document: Document) -> str:
    lines = [document.title, ""]
    lines += [f"{name}: {value}" for name, value in document.details]
    if document.summary:
        lines += ["", document.labels.summary, "", document.summary]
    for heading, items in (
        (document.labels.key_points, document.key_points),
        (document.labels.tasks, [f"[{task.clock}] {task.text}" for task in document.tasks]),
    ):
        if items:
            lines += ["", heading, "", *(f"- {item}" for item in items)]
    if document.has_insights and document.passages:
        lines += ["", document.labels.transcript]
    for passage in document.passages:
        if passage.speaker:
            lines += ["", f"{passage.speaker}:"]
        lines += ["", f"[{passage.clock}] {passage.text}"]
    return "\n".join(lines) + "\n"


def render_markdown(document: Document) -> str:
    blocks = [f"# {escape_inline(document.title)}"]
    blocks.append("\n".join(f"- **{name}:** {escape_inline(value)}" for name, value in document.details))
    if document.summary:
        blocks += [f"## {document.labels.summary}", escape_markdown(document.summary).replace("\n", "  \n")]
    if document.key_points:
        blocks.append(f"## {document.labels.key_points}")
        blocks.append("\n".join(f"- {escape_markdown(item)}" for item in document.key_points))
    if document.tasks:
        blocks.append(f"## {document.labels.tasks}")
        blocks.append(
            "\n".join(f"- [ ] `{task.clock}` {escape_inline(task.text)}" for task in document.tasks)
        )
    if document.passages:
        blocks.append(f"## {document.labels.transcript}")
    for passage in document.passages:
        if passage.speaker:
            blocks.append(f"**{escape_inline(passage.speaker)}**")
        first, *rest = passage.text.split("\n")
        lines = [f"`{passage.clock}` {escape_inline(first)}", *map(escape_markdown, rest)]
        blocks.append("  \n".join(lines))
    return "\n\n".join(blocks) + "\n"


def escape_markdown(text: str) -> str:
    return MARKDOWN_LINE_START.sub(_escape_line_start, escape_inline(text))


def escape_inline(text: str) -> str:
    parts = WEB_ADDRESS.split(text)
    parts[::2] = [MARKDOWN_ENTITY.sub(r"\\&", MARKDOWN_SPECIAL.sub(r"\\\1", part)) for part in parts[::2]]
    return "".join(parts)


def _escape_line_start(match: re.Match[str]) -> str:
    indent, sign = match.groups()
    return f"{indent}{sign}\\" if sign[0].isdigit() else f"{indent}\\{sign}"
