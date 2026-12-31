from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import pairwise

from ..text.sentences import bare, is_sentence_end, word_set
from ..text.timing import spread
from ..types import Word
from .document import single_line
from .labels import labels_for, speaker_name

LINE_LENGTH = 42
SHORTEST_MS = 1000
LONGEST_SECONDS = 7.0
COMFORTABLE_CHARACTERS_PER_SECOND = 17
SILENCE = 1.0
CONNECTING_WORDS = word_set(
    "der die das den dem des ein eine einen einem einer und oder aber dass weil wenn in im an am auf aus "
    "bei mit von vom zu zum zur nach für über unter vor durch gegen ohne um als wie nicht sehr mein dein "
    "sein ihr unser ich du er sie es wir man the a an and or but that because if on at of to from with by "
    "about not very my your his her its our their i you he she it we they is are was were"
)


@dataclass(frozen=True, slots=True)
class Cue:
    start: int
    end: int
    lines: tuple[str, ...]
    speakers: tuple[str | None, ...]


def render_srt(note: dict) -> str:
    blocks = [
        f"{number}\n{_clock(cue.start, ',')} --> {_clock(cue.end, ',')}\n"
        + "\n".join(line.replace("-->", "->") for line in cue.lines)
        for number, cue in enumerate(build_cues(note), start=1)
    ]
    return "\n\n".join(blocks) + "\n" if blocks else ""


def render_vtt(note: dict) -> str:
    blocks = ["WEBVTT"]
    for cue in build_cues(note):
        lines = [_escape_vtt(line) for line in cue.lines]
        if len(cue.speakers) == len(lines):
            lines = [_voice(speaker) + line for speaker, line in zip(cue.speakers, lines, strict=True)]
        else:
            lines[0] = _voice(cue.speakers[0]) + lines[0]
        blocks.append(f"{_clock(cue.start, '.')} --> {_clock(cue.end, '.')}\n" + "\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def build_cues(note: dict) -> list[Cue]:
    labels = labels_for(note["language"])
    names = {speaker["id"]: single_line(speaker_name(speaker, labels)) for speaker in note["speakers"]}
    cues: list[Cue] = []
    for segment in note["segments"]:
        speaker = names.get(segment["speaker_id"])
        for words in split_words(timed_words(segment)):
            start, end = round(words[0].start * 1000), round(words[-1].end * 1000)
            cues.append(Cue(start, end, break_lines([word.text for word in words]), (speaker,)))
    return _without_overlap(_joined_replies(cues))


def timed_words(segment: dict) -> list[Word]:
    return [part for word in aligned_words(segment) for part in _fitting_parts(word)]


def aligned_words(segment: dict) -> list[Word]:
    tokens = single_line(segment["text"]).split()
    if not tokens:
        return []
    known = [Word(start, end, text) for start, end, text in segment["words"] or ()]
    whole = Word(segment["start"], max(segment["end"], segment["start"]), segment["text"])
    return _align(tokens, known, whole) if known else spread(tokens, [whole])


def _align(tokens: Sequence[str], known: Sequence[Word], whole: Word) -> list[Word]:
    matcher = SequenceMatcher(None, [word.text for word in known], tokens, autojunk=False)
    words: list[Word] = []
    for kind, first, last, start, end in matcher.get_opcodes():
        if start == end:
            continue
        if kind == "insert":
            before = known[first - 1].end if first else whole.start
            after = known[first].start if first < len(known) else max(whole.end, before)
            words += spread(tokens[start:end], [Word(before, max(before, after), "")])
        else:
            words += spread(tokens[start:end], known[first:last])
    return words


def _fitting_parts(word: Word) -> list[Word]:
    if len(word.text) <= LINE_LENGTH:
        return [word]
    pieces = [word.text[at : at + LINE_LENGTH] for at in range(0, len(word.text), LINE_LENGTH)]
    return spread(pieces, [word])


def split_words(words: Sequence[Word]) -> list[Sequence[Word]]:
    tokens = [word.text for word in words]
    endings = [_ending_cost(words, tokens, index) for index in range(len(words))]
    best: list[tuple[float, int]] = [(0.0, 0)]
    for end in range(1, len(words) + 1):
        choices = []
        for start in range(end - 1, -1, -1):
            lines = break_lines(tokens[start:end])
            if not lines:
                break
            finished = sum(cost == 0 for cost in endings[start : end - 1])
            tidy = not endings[end - 1] and (len(lines) == 1 or lines[0][-1] in ".!?")
            mixed = finished * (1 if tidy else 9)
            cost = best[start][0] + _cue_cost(words, start, end) + endings[end - 1] + mixed
            choices.append((cost, start))
        best.append(min(choices))
    cuts = [len(words)]
    while cuts[-1]:
        cuts.append(best[cuts[-1]][1])
    cuts.reverse()
    return [words[start:end] for start, end in pairwise(cuts)]


def _cue_cost(words: Sequence[Word], start: int, end: int) -> float:
    seconds = words[end - 1].end - words[start].start
    cost = 6.0
    if seconds < SHORTEST_MS / 1000:
        cost += 15
    if seconds > LONGEST_SECONDS:
        cost += 20
    silences = sum(words[at].start - words[at - 1].end >= SILENCE for at in range(start + 1, end))
    return cost + 25 * silences


def _ending_cost(words: Sequence[Word], tokens: Sequence[str], index: int) -> float:
    if index == len(words) - 1 or is_sentence_end(tokens, index):
        return 0
    if tokens[index][-1] in ",;:":
        return 4
    if words[index + 1].start - words[index].end >= 0.3:
        return 5
    return 18 if bare(tokens[index]).casefold() in CONNECTING_WORDS else 10


def break_lines(tokens: Sequence[str]) -> tuple[str, ...]:
    text = " ".join(tokens)
    if len(text) <= LINE_LENGTH:
        return (text,)
    if len(text) > 2 * LINE_LENGTH + 1:
        return ()
    choices = []
    for at in range(1, len(tokens)):
        first, second = " ".join(tokens[:at]), " ".join(tokens[at:])
        if max(len(first), len(second)) <= LINE_LENGTH:
            cost = abs(len(first) - len(second)) / 4
            if first[-1] in ",;:.!?":
                cost -= 4
            elif bare(tokens[at - 1]).casefold() in CONNECTING_WORDS:
                cost += 6
            choices.append((cost, (first, second)))
    return min(choices)[1] if choices else ()


def _joined_replies(cues: Sequence[Cue]) -> list[Cue]:
    result: list[Cue] = []
    for cue in cues:
        last = result[-1] if result else None
        if last and cue.start - last.start < SHORTEST_MS and _can_share(last, cue):
            lines = (f"- {last.lines[0]}", f"- {cue.lines[0]}")
            result[-1] = Cue(last.start, max(last.end, cue.end), lines, (*last.speakers, *cue.speakers))
        else:
            result.append(cue)
    return result


def _can_share(first: Cue, second: Cue) -> bool:
    return (
        first.speakers != second.speakers
        and len(first.lines) == len(second.lines) == len(first.speakers) == 1
        and max(len(first.lines[0]), len(second.lines[0])) <= LINE_LENGTH - 2
    )


def _without_overlap(cues: Sequence[Cue]) -> list[Cue]:
    result: list[Cue] = []
    for index, cue in enumerate(cues):
        start = max(cue.start, result[-1].end) if result else cue.start
        shortest = start + SHORTEST_MS
        reading = start + round(1000 * sum(map(len, cue.lines)) / COMFORTABLE_CHARACTERS_PER_SECOND)
        following = cues[index + 1].start if index + 1 < len(cues) else max(cue.end, reading)
        end = max(shortest, min(max(cue.end, reading), max(following, start)))
        result.append(Cue(start, end, cue.lines, cue.speakers))
    return result


def _voice(name: str | None) -> str:
    return f"<v {_escape_vtt(name)}>" if name else ""


def _escape_vtt(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _clock(milliseconds: int, separator: str) -> str:
    seconds, rest = divmod(milliseconds, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}{separator}{rest:03}"
