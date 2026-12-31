from __future__ import annotations

from collections import Counter

from voicenotes.store import Library
from voicenotes.store.signature import SLICES, draw_signature

LEVELS = [0.5] * SLICES


def owners(
    spans: list[tuple[float, float, int | None]], duration: float, levels: list[float] = LEVELS
) -> list:
    return [owner for owner, _ in draw_signature(levels, duration, spans)]


def test_short_answers_survive_in_a_long_lesson() -> None:
    lesson = [
        (0.0, 1000.0, 1),
        (1000.0, 1004.0, 2),
        (1004.0, 2000.0, 1),
        (2000.0, 2003.0, 3),
        (2003.0, 2700.0, 1),
    ]
    shares = Counter(owners(lesson, 2700.0))
    assert shares == {1: SLICES - 2, 2: 1, 3: 1}
    assert owners(lesson, 2700.0)[int(1002 / 37.5)] == 2


def test_slices_follow_the_share_of_talking_time() -> None:
    lesson = [(minute * 60.0, minute * 60.0 + 40.0, 1) for minute in range(45)]
    lesson += [(minute * 60.0 + 40.0, minute * 60.0 + 60.0, 2) for minute in range(45)]
    shares = Counter(owners(lesson, 2700.0))
    assert shares[2] == SLICES // 3
    assert shares[1] == SLICES - SLICES // 3


def test_nobody_gets_a_slice_without_talking_in_it() -> None:
    lesson = [(0.0, 10.0, 1), (10.0, 20.0, 2), (60.0, 72.0, 3)]
    drawn = owners(lesson, 72.0)
    assert drawn[:10] == [1] * 10
    assert drawn[10:20] == [2] * 10
    assert drawn[20:60] == [None] * 40
    assert drawn[60:] == [3] * 12


def test_one_speaker_and_silence() -> None:
    assert Counter(owners([(0.0, 36.0, 7)], 72.0)) == {7: 36, None: 36}
    assert Counter(owners([], 72.0)) == {None: SLICES}
    assert Counter(owners([(0.0, 72.0, None)], 72.0)) == {None: SLICES}


def test_more_speakers_than_slices() -> None:
    crowd = [(number * 0.5, number * 0.5 + 0.5, number) for number in range(200)]
    drawn = owners(crowd, 100.0)
    assert len(set(drawn)) == SLICES
    assert None not in drawn
    everyone_at_once = [(0.0, 1.0, number) for number in range(5)]
    assert len(owners(everyone_at_once, 1.0, [0.5] * 3)) == 3


def test_nothing_to_draw() -> None:
    assert draw_signature([], 10.0, [(0.0, 1.0, 1)]) == []
    assert draw_signature(LEVELS, 0.0, []) == []


def test_hidden_speakers_keep_their_slices(library: Library) -> None:
    from conftest import LESSON

    note_id = library.create_note(title="Biologie", source="file", status="processing")["id"]
    library.save_analysis(note_id, LESSON, levels=LEVELS)
    before = library.note_summary(note_id)["signature"]
    student = library.note_speakers(note_id)[1]["id"]
    library.update_speaker(note_id, student, {"hidden": True})
    assert library.note_summary(note_id)["signature"] == before
    assert student in {owner for owner, _ in before}
