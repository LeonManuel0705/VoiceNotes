from __future__ import annotations

from collections.abc import Sequence

from .answers import Task
from .corrections import names_only_a_date
from .dates import asks_for_later
from .evidence import Evidence, says_the_same
from .exams import announces_exam, is_certain
from .interview import Interview
from .waivers import without_waived

MOST_CANDIDATES = 40


def confirmed_tasks(tasks: Sequence[Task], evidence: Evidence, interview: Interview) -> list[dict]:
    wording: dict[int, str] = {}
    for task in tasks:
        index = evidence.best_sentence(task)
        if index is not None:
            wording.setdefault(index, task.text)
    overlooked = [index for index in evidence.indices(asks_for_later) if index not in wording]
    overlooked.sort(key=lambda index: (evidence.is_dated(index), index), reverse=True)
    places_left = max(0, MOST_CANDIDATES - len(wording))
    candidates = {*wording, *overlooked[:places_left], *evidence.indices(announces_exam)}
    judged = {index: _is_assigned(index, evidence, interview) for index in sorted(candidates)}
    for index in [index for index, assigned in judged.items() if assigned]:
        for neighbour in evidence.dated_neighbours(index):
            if neighbour not in judged:
                judged[neighbour] = _is_assigned(neighbour, evidence, interview)
    found: dict[str, dict] = {}
    for index in sorted(index for index, assigned in judged.items() if assigned):
        said, task, place = evidence.sentence(index), wording.get(index), evidence.place(index)
        text = task if task and says_the_same(task, said) else evidence.quotation(index)
        found.setdefault(text, {"text": text, "segment_id": place.segment_id, "start": place.start})
    return list(found.values())


def _is_assigned(index: int, evidence: Evidence, interview: Interview) -> bool:
    sentence = without_waived(evidence.sentence(index))
    if not sentence or sentence.endswith("?") or names_only_a_date(sentence):
        return False
    if interview.knows_dates and not evidence.is_about_later(index):
        return False
    if announces_exam(sentence) and is_certain(sentence, evidence.following(index)):
        return True
    return interview.assigns_something(sentence, evidence.context(index))
