from __future__ import annotations

import re
import unicodedata
from functools import cache

ONES = {
    "null": 0, "ein": 1, "eins": 1, "zwei": 2, "zwo": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6,
    "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12, "dreizehn": 13, "vierzehn": 14,
    "fünfzehn": 15, "sechzehn": 16, "siebzehn": 17, "achtzehn": 18, "neunzehn": 19,
}  # fmt: skip
TENS = {
    "zwanzig": 20, "dreissig": 30, "dreißig": 30, "vierzig": 40, "fünfzig": 50, "sechzig": 60,
    "siebzig": 70, "achtzig": 80, "neunzig": 90,
}  # fmt: skip
ORDINALS = {"erst": 1, "zweit": 2, "dritt": 3, "viert": 4, "siebt": 7, "acht": 8}
ENDINGS = ("en", "er", "es", "em", "e")
SYMBOLS = {
    "%": " prozent ", "€": " euro ", "$": " dollar ", "&": " und ", "°c": " grad celsius ",
    "°f": " grad fahrenheit ", "°": " grad ", "+": " plus ",
}  # fmt: skip
UNITS = {
    "km": "kilometer", "km/h": "stundenkilometer", "kg": "kilogramm", "cm": "zentimeter",
    "mm": "millimeter", "m": "meter", "g": "gramm", "ml": "milliliter", "l": "liter", "ghz": "gigahertz",
    "mhz": "megahertz", "mio": "millionen", "mrd": "milliarden",
}  # fmt: skip
ABBREVIATIONS = {
    r"\bz\. ?b\.": "zum beispiel", r"\bd\. ?h\.": "das heisst", r"\bu\. ?a\.": "unter anderem",
    r"\bdr\.": "doktor", r"\bprof\.": "professor", r"\bst\.": "sankt", r"\bca\.": "circa",
    r"\bbzw\.": "beziehungsweise", r"\busw\.": "und so weiter", r"\betc\.": "et cetera",
    r"\bnr\.": "nummer", r"\bv\. ?chr\.": "vor christus", r"\bn\. ?chr\.": "nach christus",
}  # fmt: skip
OLD_SPELLING = {
    r"\bgieb(t|st)\b": r"gib\1", r"\bsey(n|d|en)?\b": r"sei\1", r"\bbey": "bei",
    r"\bth(u[nrte]|ü[rt]|eil|al|at|ier|or)": r"t\1", r"th(um|ums|ümer|ümern|ume)\b": r"t\1",
    r"(mu|ro|wer|ra|no|wir|wa)th": r"\1t", r"ir(en|t|te|ten|ung|ter|te[ns])\b": r"ier\1",
    r"ier?er(en|t|ung)\b": r"ier\1", r"niß\b": "nis", r"\bcapit": "kapit",
    r"\blieutenant": "leutnant", r"\btodt": "tot", r"\bcivil": "zivil", r"\bcentr": "zentr",
    r"\bprocess": "prozess", r"\bprincip": "prinzip", r"\bcultur": "kultur", r"\bspecie": "spezie",
    r"\bofficier": "offizier", r"\bsocial": "sozial", r"\bcompagnie": "kompanie",
}  # fmt: skip


@cache
def cardinal(word: str) -> int | None:
    if word in ONES:
        return ONES[word]
    if word in TENS:
        return TENS[word]
    for name, factor in (("tausend", 1000), ("hundert", 100)):
        head, found, tail = word.partition(name)
        if not found:
            continue
        before = cardinal(head) if head else 1
        after = cardinal(tail.removeprefix("und")) if tail and tail != "und" else 0
        return None if before is None or after is None or before >= 100 * factor else before * factor + after
    head, found, tail = word.partition("und")
    if found and tail in TENS and ONES.get(head, 10) < 10:
        return TENS[tail] + ONES[head]
    return None


@cache
def ordinal(word: str) -> int | None:
    for ending in ENDINGS:
        stem = word.removesuffix(ending)
        if stem == word:
            continue
        if stem in ORDINALS:
            return ORDINALS[stem]
        for suffix in ("st", "t"):
            value = cardinal(stem.removesuffix(suffix)) if stem.endswith(suffix) else None
            if value is not None and value > 2:
                return value
    return None


def number(word: str) -> str:
    if not word[0].isalpha():
        return word
    value = cardinal(word)
    if value is None:
        value = ordinal(word)
    return word if value is None else str(value)


def modern(text: str) -> str:
    for pattern, replacement in OLD_SPELLING.items():
        text = re.sub(pattern, replacement, text)
    return text


def words(text: str, modernise: bool = True) -> list[str]:
    text = unicodedata.normalize("NFC", text).lower()
    text = re.sub(r"(?<=\d)[.\s\u202f\u00a0](?=\d{3}\b)", "", text)
    text = re.sub(r"\b(\d{1,2})[.:](\d{2}) ?uhr\b", r"\1 uhr \2", text)
    text = re.sub(r"\buhr 00\b", "uhr", text)
    text = re.sub(r"(?<=\d),(?=\d)", " komma ", text)
    text = re.sub(r"(?<!\S)[-−–] ?(?=\d)", "minus ", text)
    text = re.sub(r"(?<=\d)(?=[^\W\d_])", " ", text)
    for pattern, replacement in ABBREVIATIONS.items():
        text = re.sub(pattern, replacement, text)
    for symbol, replacement in SYMBOLS.items():
        text = text.replace(symbol, replacement)
    if modernise:
        text = modern(text)
    text = re.sub(r"(?<=\d) ?(km/h|[a-z]{1,3})\b", lambda match: " " + UNITS.get(match[1], match[1]), text)
    text = text.replace("ß", "ss").replace("'", "").replace("’", "")
    tokens = re.sub(r"[^\w\s]|_", " ", text).split()
    return [number(token).lstrip("0") or "0" if token else token for token in tokens]
