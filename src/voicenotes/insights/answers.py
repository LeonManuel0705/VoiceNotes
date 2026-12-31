from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass

THOUGHTS = re.compile(r"<think>.*?(?:</think>|$)", re.DOTALL)
TRAILING_COMMA = re.compile(r",(\s*[}\]])")
MISSING_COMMA = re.compile(r'("|\}|\])(\s*\n\s*)(?=["{])')
GERMAN_QUOTE_CLOSED_WRONG = re.compile(r'„([^"“”„\n]*)"')
DECORATION = re.compile(r"\*\*|__|^\s*(?:[-*•]|\d+[.)])\s+")
DASH = re.compile(r"\s+[–—]\s+")
RANGE = re.compile(r"(?<=\d)[–—](?=\d)")
CLOSING = {"{": "}", "[": "]"}


class AnswerError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Task:
    text: str
    quote: str


@dataclass(frozen=True, slots=True)
class Overview:
    summary: str
    key_points: tuple[str, ...]
    topics: tuple[str, ...] = ()


def parse_overview(raw: str) -> Overview:
    fields = _read_object(THOUGHTS.sub("", raw))
    summary = fields.get("summary")
    if isinstance(summary, list):
        summary = " ".join(item for item in summary if isinstance(item, str))
    if not isinstance(summary, str) or not summary.strip():
        raise AnswerError('the field "summary" is missing')
    key_points = tuple(_texts(fields, "key_points"))
    if not key_points:
        raise AnswerError('the field "key_points" is missing')
    return Overview(_plain(summary), key_points, tuple(_texts(fields, "topics")))


def parse_tasks(raw: str) -> tuple[Task, ...]:
    items = _read_object(THOUGHTS.sub("", raw)).get("tasks")
    if not isinstance(items, list):
        raise AnswerError('the field "tasks" is not a list')
    return tuple(
        Task(_plain(item["task"]), item["quote"].strip())
        for item in items
        if isinstance(item, dict)
        and isinstance(item.get("task"), str)
        and isinstance(item.get("quote"), str)
        and _plain(item["task"])
    )


def parse_verdict(raw: str) -> bool:
    fields = _read_object(THOUGHTS.sub("", raw))
    who, when = fields.get("who"), fields.get("when")
    is_homework = who == "students" and when in ("home", "bring")
    is_exam = who in ("students", "teacher") and when == "exam"
    return fields.get("valid") == "yes" and (is_homework or is_exam)


def _read_object(text: str) -> dict:
    start = text.find("{")
    if start < 0:
        raise AnswerError("it contains no JSON object")
    problem = "it is not valid JSON"
    for candidate in _repairs(text[start:]):
        try:
            fields, _ = json.JSONDecoder(strict=False).raw_decode(candidate)
        except json.JSONDecodeError as error:
            problem = f"it is not valid JSON ({error.msg})"
            continue
        if isinstance(fields, dict):
            return fields
    raise AnswerError(problem)


def _repairs(text: str) -> Iterator[str]:
    yield text
    text = GERMAN_QUOTE_CLOSED_WRONG.sub(r"„\1“", text)
    yield text
    text = TRAILING_COMMA.sub(r"\1", MISSING_COMMA.sub(r"\1,\2", text))
    yield text
    yield _closed(text)


def _closed(text: str) -> str:
    waiting: list[str] = []
    inside = escaped = False
    for character in text:
        if escaped:
            escaped = False
        elif character == "\\":
            escaped = inside
        elif character == '"':
            inside = not inside
        elif not inside and character in CLOSING:
            waiting.append(CLOSING[character])
        elif not inside and waiting and character == waiting[-1]:
            waiting.pop()
    ending = text + '"' if inside else text.rstrip().rstrip(",")
    return ending + "".join(reversed(waiting))


def _texts(fields: dict, name: str) -> Iterator[str]:
    items = fields.get(name) or []
    if not isinstance(items, list):
        raise AnswerError(f'the field "{name}" is not a list')
    seen: set[str] = set()
    for item in items:
        if isinstance(item, dict):
            item = next((value for value in item.values() if isinstance(value, str)), "")
        text = _plain(item) if isinstance(item, str) else ""
        if text and text.casefold() not in seen:
            seen.add(text.casefold())
            yield text


def _plain(text: str) -> str:
    return " ".join(RANGE.sub("-", DASH.sub(", ", DECORATION.sub("", text))).split())
