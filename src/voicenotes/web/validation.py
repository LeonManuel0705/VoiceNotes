from __future__ import annotations

import json

from flask import current_app, request

from ..export import FORMATS
from ..services import Services
from ..store import Invalid
from ..store.preferences import LANGUAGE

LONGEST_NAME = 200
LONGEST_TEXT = 20_000
MOST_TAGS = 50
LARGEST_ID = 2**63 - 1


def services() -> Services:
    return current_app.extensions["voicenotes"]


def browser_language() -> str:
    return request.accept_languages.best_match(["de", "en"], default="en")


def json_body(*allowed: str) -> dict:
    if not request.get_data(cache=True):
        return {}
    try:
        data = request.get_json()
        json.dumps(data, ensure_ascii=False).encode()
    except RecursionError:
        raise Invalid("The request body is nested too deeply.") from None
    except UnicodeEncodeError:
        raise Invalid("The request body contains broken characters.") from None
    if not isinstance(data, dict):
        raise Invalid("The request body has to be a JSON object.")
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        raise Invalid(f"Unknown field: {', '.join(unknown)}.")
    return data


def text(data: dict, name: str, *, longest: int = LONGEST_NAME) -> str:
    value = data.get(name)
    if not isinstance(value, str) or not value.strip():
        raise Invalid(f"{name} has to be a text that is not empty.")
    if len(value) > longest:
        raise Invalid(f"{name} is longer than {longest} characters.")
    return value


def optional_text(data: dict, name: str, *, longest: int = LONGEST_NAME) -> str | None:
    return text(data, name, longest=longest) if data.get(name) is not None else None


def flag(data: dict, name: str) -> bool:
    value = data.get(name)
    if not isinstance(value, bool):
        raise Invalid(f"{name} has to be true or false.")
    return value


def number(data: dict, name: str, *, least: int = 1, most: int = LARGEST_ID) -> int:
    value = data.get(name)
    if not isinstance(value, int) or isinstance(value, bool) or not least <= value <= most:
        raise Invalid(f"{name} has to be a whole number from {least} to {most}.")
    return value


def optional_number(data: dict, name: str, *, least: int = 1, most: int = LARGEST_ID) -> int | None:
    return number(data, name, least=least, most=most) if data.get(name) is not None else None


def language(data: dict, name: str = "language") -> str | None:
    value = optional_text(data, name, longest=4)
    if value is not None and not LANGUAGE.fullmatch(value):
        raise Invalid("language has to be auto or a language code such as de or en.")
    return value


def tags(data: dict) -> list[str]:
    value = data.get("tags")
    if not isinstance(value, list) or len(value) > MOST_TAGS:
        raise Invalid(f"tags has to be a list of at most {MOST_TAGS} texts.")
    return [text({"tag": tag}, "tag", longest=60) for tag in value]


def query_number(
    name: str, default: int | None = None, *, least: int = 1, most: int = LARGEST_ID
) -> int | None:
    value = request.args.get(name)
    if value is None or value == "":
        return default
    if not (value.isascii() and value.isdecimal()) or not least <= int(value) <= most:
        raise Invalid(f"{name} has to be a whole number from {least} to {most}.")
    return int(value)


def query_flag(name: str) -> bool:
    return request.args.get(name) in ("1", "true")


def query_format() -> str:
    value = request.args.get("format", "")
    if value not in FORMATS:
        raise Invalid(f"format has to be one of {', '.join(FORMATS)}.")
    return value
