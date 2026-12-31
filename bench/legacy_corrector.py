# ruff: noqa
from __future__ import annotations

import re


class TextCorrector:
    def __init__(self, language: str = "de"):
        self.language = language
        self.corrections_cache = {}
        self._init_patterns()

    def _init_patterns(self):
        self.filler_patterns = {
            "de": [
                (r"\b(ähm?|öhm?|hmm?|hm)\b", ""),
                (r"\b(also\s+ja|ja\s+also)\b", ""),
                (r"\b(sozusagen|quasi|halt|eben)\b", ""),
                (r"\b(ich\s+meine?)\s*,?\s*", ""),
            ],
            "en": [
                (r"\b(um+|uh+|er+|hmm?)\b", ""),
                (r"\b(you\s+know|i\s+mean|like)\b", ""),
                (r"\b(basically|actually|literally)\b", ""),
            ],
        }

        self.common_errors = {
            "de": {
                r"\bdas\s+das\b": "das",
                r"\bund\s+und\b": "und",
                r"\bist\s+ist\b": "ist",
                r"\bein\s+ein\b": "ein",
                r"\bdie\s+die\b": "die",
                r"\bder\s+der\b": "der",
                r"\bzu\s+zu\b": "zu",
                r"\bso\s+so\b": "so",
                r"\bwir\s+wir\b": "wir",
                r"\bsie\s+sie\b": "sie",
            },
            "en": {
                r"\bthe\s+the\b": "the",
                r"\band\s+and\b": "and",
                r"\bis\s+is\b": "is",
                r"\ba\s+a\b": "a",
                r"\bto\s+to\b": "to",
                r"\bof\s+of\b": "of",
            },
        }

        self.lowercase_words = {
            "de": [
                "und",
                "oder",
                "aber",
                "denn",
                "weil",
                "dass",
                "wenn",
                "als",
                "ob",
                "damit",
                "der",
                "die",
                "das",
                "den",
                "dem",
                "des",
                "ein",
                "eine",
                "einer",
                "einem",
                "zu",
                "von",
                "mit",
                "bei",
                "nach",
                "aus",
                "für",
                "über",
                "unter",
                "zwischen",
                "ist",
                "sind",
                "war",
                "waren",
                "hat",
                "haben",
                "wird",
                "werden",
                "kann",
                "können",
                "ich",
                "du",
                "er",
                "sie",
                "es",
                "wir",
                "ihr",
                "man",
                "sich",
                "nicht",
                "auch",
            ],
            "en": [
                "and",
                "or",
                "but",
                "the",
                "a",
                "an",
                "is",
                "are",
                "was",
                "were",
                "has",
                "have",
                "to",
                "of",
                "in",
                "on",
                "at",
                "for",
                "with",
                "from",
                "by",
                "about",
                "into",
                "i",
                "you",
                "he",
                "she",
                "it",
                "we",
                "they",
                "this",
                "that",
                "not",
                "also",
            ],
        }

        self.number_words_de = {
            "null": "0",
            "eins": "1",
            "zwei": "2",
            "drei": "3",
            "vier": "4",
            "fünf": "5",
            "sechs": "6",
            "sieben": "7",
            "acht": "8",
            "neun": "9",
            "zehn": "10",
            "elf": "11",
            "zwölf": "12",
            "dreizehn": "13",
            "vierzehn": "14",
            "fünfzehn": "15",
            "sechzehn": "16",
            "siebzehn": "17",
            "achtzehn": "18",
            "neunzehn": "19",
            "zwanzig": "20",
            "dreißig": "30",
            "vierzig": "40",
            "fünfzig": "50",
            "sechzig": "60",
            "siebzig": "70",
            "achtzig": "80",
            "neunzig": "90",
            "hundert": "100",
            "tausend": "1000",
            "million": "1000000",
            "einundzwanzig": "21",
            "zweiundzwanzig": "22",
            "dreiundzwanzig": "23",
            "vierundzwanzig": "24",
            "fünfundzwanzig": "25",
            "sechsundzwanzig": "26",
            "siebenundzwanzig": "27",
            "achtundzwanzig": "28",
            "neunundzwanzig": "29",
            "einunddreißig": "31",
            "zweiunddreißig": "32",
            "einundvierzig": "41",
            "zweiundvierzig": "42",
            "einundfünfzig": "51",
            "zweiundfünfzig": "52",
        }

        self.number_words_en = {
            "zero": "0",
            "one": "1",
            "two": "2",
            "three": "3",
            "four": "4",
            "five": "5",
            "six": "6",
            "seven": "7",
            "eight": "8",
            "nine": "9",
            "ten": "10",
            "eleven": "11",
            "twelve": "12",
            "thirteen": "13",
            "fourteen": "14",
            "fifteen": "15",
            "sixteen": "16",
            "seventeen": "17",
            "eighteen": "18",
            "nineteen": "19",
            "twenty": "20",
            "thirty": "30",
            "forty": "40",
            "fifty": "50",
            "sixty": "60",
            "seventy": "70",
            "eighty": "80",
            "ninety": "90",
            "hundred": "100",
            "thousand": "1000",
            "million": "1000000",
        }

        self.url_triggers = [
            "slash",
            "http",
            "https",
            "www",
            "punkt",
            "dot",
            "at",
            "colon",
            "doppelpunkt",
            "schrägstrich",
        ]

        self.domain_endings = [".com", ".de", ".org", ".net", ".io", ".edu", ".gov", ".co", ".info"]

        self.english_tech_corrections = {
            "rekarding": "recording",
            "rekord": "record",
            "rekords": "records",
            "rekorder": "recorder",
            "seyf": "save",
            "seif": "save",
            "lokal": "local",
            "lokale": "local",
            "lokalhost": "localhost",
            "lokel": "local",
            "lokälhost": "localhost",
            "serfer": "server",
            "datei": "file",
            "uploat": "upload",
            "uploaden": "upload",
            "downloat": "download",
            "downloaden": "download",
            "klick": "click",
            "klicken": "click",
        }

        self.math_operators = {}

    def _convert_numbers(self, text: str) -> str:
        lang = self.language[:2]
        number_words = self.number_words_de if lang == "de" else self.number_words_en

        words = text.split()
        result = []
        i = 0

        while i < len(words):
            word_lower = words[i].lower().rstrip(".,!?;:")
            punctuation = ""
            if words[i] and words[i][-1] in ".,!?;:":
                punctuation = words[i][-1]

            if word_lower in number_words:
                result.append(number_words[word_lower] + punctuation)
            elif lang == "de" and "und" in word_lower:
                converted = self._parse_compound_german_number(word_lower)
                if converted:
                    result.append(converted + punctuation)
                else:
                    result.append(words[i])
            else:
                result.append(words[i])
            i += 1

        return " ".join(result)

    def _parse_compound_german_number(self, word: str) -> str | None:
        ones = {
            "ein": 1,
            "zwei": 2,
            "drei": 3,
            "vier": 4,
            "fünf": 5,
            "sechs": 6,
            "sieben": 7,
            "acht": 8,
            "neun": 9,
        }
        tens = {
            "zwanzig": 20,
            "dreißig": 30,
            "vierzig": 40,
            "fünfzig": 50,
            "sechzig": 60,
            "siebzig": 70,
            "achtzig": 80,
            "neunzig": 90,
        }

        for one_word, one_val in ones.items():
            for ten_word, ten_val in tens.items():
                if word == f"{one_word}und{ten_word}":
                    return str(one_val + ten_val)

        return None

    def _detect_and_format_urls(self, text: str) -> str:
        text = re.sub(
            r"\b(http|https)\s+(doppelpunkt|colon)\s*(slash|schrägstrich)\s*(slash|schrägstrich)\s*",
            r"https://",
            text,
            flags=re.IGNORECASE,
        )

        text = re.sub(r"\b(www)\s+(punkt|dot)\s*", r"www.", text, flags=re.IGNORECASE)

        text = re.sub(
            r"\blocalhost\s+(doppelpunkt|colon)\s*(\d+)", r"localhost:\2", text, flags=re.IGNORECASE
        )
        text = re.sub(
            r"\blocal\s+host\s+(doppelpunkt|colon)\s*(\d+)", r"localhost:\2", text, flags=re.IGNORECASE
        )

        text = re.sub(
            r"\s+(punkt|dot)\s+(com|de|org|net|io|edu|gov|co|info|local|localhost)\b",
            r".\2",
            text,
            flags=re.IGNORECASE,
        )

        text = re.sub(r"\s*(slash|schrägstrich)\s*", "/", text, flags=re.IGNORECASE)

        text = re.sub(r"(https?://\S+)", lambda m: m.group(1).lower(), text)
        text = re.sub(r"\blocalhost:\d+\b", lambda m: m.group(0).lower(), text)

        return text

    def _correct_tech_terms(self, text: str) -> str:
        words = text.split()
        result = []

        for word in words:
            word_lower = word.lower().rstrip(".,!?;:")
            punctuation = ""
            if word and word[-1] in ".,!?;:":
                punctuation = word[-1]
                word_base = word[:-1]
            else:
                word_base = word

            if word_lower in self.english_tech_corrections:
                corrected = self.english_tech_corrections[word_lower]
                if word_base[0].isupper():
                    corrected = corrected.capitalize()
                result.append(corrected + punctuation)
            else:
                result.append(word)

        return " ".join(result)

    def _format_math(self, text: str) -> str:
        return text

    def _format_special_chars(self, text: str) -> str:
        replacements = {
            r"\bat\s+zeichen\b": "@",
            r"\bat\s+sign\b": "@",
            r"\bät\b": "@",
            r"\bklammeraffe\b": "@",
            r"\bunderscore\b": "_",
            r"\bunterstrich\b": "_",
            r"\bbindestrich\b": "-",
            r"\bminus\b": "-",
            r"\bplus\b": "+",
            r"\bgleich\b": "=",
            r"\bequals\b": "=",
            r"\bprozent\b": "%",
            r"\bpercent\b": "%",
            r"\beuro\b": "€",
            r"\bdollar\b": "$",
            r"\bhashtag\b": "#",
            r"\bund zeichen\b": "&",
            r"\bampersand\b": "&",
            r"\bsternchen\b": "*",
            r"\basterisk\b": "*",
        }

        for pattern, replacement in replacements.items():
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

        return text

    def _is_likely_mid_sentence(self, before_text: str, after_word: str) -> bool:
        lang = self.language[:2]
        lowercase_words = self.lowercase_words.get(lang, [])

        if after_word.lower() in lowercase_words:
            return True

        if before_text and before_text[-1] == ",":
            return True

        return False

    def correct_instant(self, text: str) -> str:
        if not text or not text.strip():
            return text

        lang = self.language[:2]

        for pattern, replacement in self.filler_patterns.get(lang, []):
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

        for pattern, replacement in self.common_errors.get(lang, {}).items():
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

        text = self._correct_tech_terms(text)
        text = self._convert_numbers(text)
        text = self._detect_and_format_urls(text)
        text = self._format_special_chars(text)
        text = self._format_math(text)

        text = re.sub(r"\s+", " ", text).strip()
        text = re.sub(r"\s+([.,!?;:])", r"\1", text)
        text = re.sub(r"([.,!?;:])\s*([.,!?;:])+", r"\1", text)

        if text and not text[0].isupper():
            text = text[0].upper() + text[1:]

        return text

    def correct_full(self, text: str, context: str | None = None) -> str:
        if not text or not text.strip():
            return text

        lang = self.language[:2]

        for pattern, replacement in self.filler_patterns.get(lang, []):
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

        for pattern, replacement in self.common_errors.get(lang, {}).items():
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

        text = self._correct_tech_terms(text)
        text = self._convert_numbers(text)
        text = self._detect_and_format_urls(text)
        text = self._format_special_chars(text)
        text = self._format_math(text)

        text = re.sub(r"\s+", " ", text).strip()
        text = re.sub(r"\s+([.,!?;:])", r"\1", text)
        text = re.sub(r"([.,!?;:])\s*([.,!?;:])+", r"\1", text)

        result = []
        i = 0
        while i < len(text):
            if text[i] == ".":
                if i + 2 < len(text) and text[i + 1] == " ":
                    next_word_match = re.match(r"\s+(\w+)", text[i + 1 :])
                    if next_word_match:
                        next_word = next_word_match.group(1)
                        before_text = text[:i]

                        if self._is_likely_mid_sentence(before_text, next_word):
                            result.append(",")
                            i += 1
                            continue

                result.append(text[i])
            else:
                result.append(text[i])
            i += 1

        text = "".join(result)

        text = re.sub(r",\s*,+", ",", text)

        if text and text[0].islower():
            text = text[0].upper() + text[1:]

        sentences = re.split(r"([.!?]\s+)", text)
        final_result = []
        for j, part in enumerate(sentences):
            if j > 0 and j - 1 < len(sentences) and re.match(r"^[.!?]\s+$", sentences[j - 1]):
                if part and len(part) > 0 and part[0].islower():
                    part = part[0].upper() + part[1:]
            final_result.append(part)

        text = "".join(final_result)

        if text and text[-1] not in ".!?":
            text += "."

        return text
