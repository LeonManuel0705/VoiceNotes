from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Sequence

from ..types import LanguageModel
from .answers import Overview, Task, parse_overview, parse_tasks
from .errors import InsightsError
from .evidence import Evidence, split_sentences
from .interview import Interview
from .passages import Passage, read_passages
from .tasks import confirmed_tasks

FEWEST_WORDS = 30
WORDS_PER_PART = 3500
MOST_SENTENCES = 8
MOST_KEY_POINTS = 10
MOST_TOPICS = 6
LOADED = 0.1


def summarise(model: LanguageModel, note: dict, on_progress: Callable[[float], None] | None = None) -> dict:
    passages = read_passages(note)
    words = sum(len(passage.tokens) for passage in passages)
    if words < FEWEST_WORDS:
        raise InsightsError("There is too little speech in this note to summarise it.")
    parts = list(_parts(passages, words))
    steps = 2 * len(parts) + (len(parts) > 1) + 1
    report = on_progress or (lambda progress: None)
    report(0.0)
    overviews: list[Overview] = []
    tasks: list[Task] = []
    interview = Interview(model, note["language"])
    evidence = Evidence(passages)
    model.load()
    try:
        report(LOADED)
        for done, part in enumerate(parts):
            overviews.append(interview.ask(interview.prompts.overview, _transcript(part), parse_overview))
            report(LOADED + (1 - LOADED) * (2 * done + 1) / steps)
            tasks += interview.ask(interview.prompts.tasks, _transcript(part), parse_tasks)
            report(LOADED + (1 - LOADED) * (2 * done + 2) / steps)
        whole = overviews[0]
        if len(overviews) > 1:
            whole = interview.ask(interview.prompts.combine, _notes(overviews), parse_overview)
            report(LOADED + (1 - LOADED) * (steps - 1) / steps)
        confirmed = confirmed_tasks(tasks, evidence, interview)
    finally:
        model.unload()
    report(1.0)
    return {**_checked(whole, evidence), "tasks": confirmed, "model": model.name}


def _parts(passages: Sequence[Passage], words: int) -> Iterator[list[Passage]]:
    count = math.ceil(words / WORDS_PER_PART)
    part: list[Passage] = []
    seen = made = 0
    for passage in passages:
        part.append(passage)
        seen += len(passage.tokens)
        if made + 1 < count and seen >= words * (made + 1) / count:
            yield part
            part = []
            made += 1
    if part:
        yield part


def _transcript(passages: Sequence[Passage]) -> str:
    return "\n".join(
        f"{passage.speaker}: {passage.text}" if passage.speaker else passage.text for passage in passages
    )


def _notes(overviews: Sequence[Overview]) -> str:
    return "\n\n".join(
        "\n".join([f"{number}. {overview.summary}", *(f"- {point}" for point in overview.key_points)])
        for number, overview in enumerate(overviews, start=1)
    )


def _checked(overview: Overview, evidence: Evidence) -> dict:
    sentences = dict.fromkeys(filter(evidence.supports_numbers, split_sentences(overview.summary)))
    if not sentences:
        raise InsightsError("The summary did not match the note and was discarded.")
    return {
        "summary": " ".join(list(sentences)[:MOST_SENTENCES]),
        "key_points": list(filter(evidence.supports_numbers, overview.key_points))[:MOST_KEY_POINTS],
        "topics": list(overview.topics[:MOST_TOPICS]),
    }
