from __future__ import annotations

import numpy as np
import pytest
from conftest import LESSON, analysis_of, spoken, unit

from voicenotes.store import Conflict, Invalid, Library, NotFound
from voicenotes.types import Analysis


def make(library: Library, analysis=LESSON, encoder: str = "fake-voices") -> dict:
    note_id = library.create_note(title="Biologie", source="file", status="processing")["id"]
    library.save_analysis(note_id, analysis, encoder=encoder)
    return library.note(note_id)


def test_focus_hides_everyone_else_and_shows_all_again(library: Library) -> None:
    note = make(library)
    teacher = note["speakers"][0]["id"]
    focused = library.focus_speaker(note["id"], teacher, True)
    assert [speaker["hidden"] for speaker in focused] == [False, True]
    shown = library.focus_speaker(note["id"], teacher, False)
    assert [speaker["hidden"] for speaker in shown] == [False, False]


def test_focus_shows_a_speaker_that_was_hidden(library: Library) -> None:
    note = make(library)
    student = note["speakers"][1]["id"]
    library.update_speaker(note["id"], student, {"hidden": True})
    focused = library.focus_speaker(note["id"], student, True)
    assert [speaker["hidden"] for speaker in focused] == [True, False]


def test_merging_moves_segments_and_blends_the_voice(library: Library) -> None:
    note = make(library)
    teacher, student = (speaker["id"] for speaker in note["speakers"])
    library.update_speaker(note["id"], student, {"label": "Mira"})
    merged = library.merge_speakers(note["id"], student, teacher)
    assert len(merged["speakers"]) == 1
    assert merged["speakers"][0]["label"] == "Mira"
    assert merged["speakers"][0]["seconds"] == 10.0
    assert {segment["speaker_id"] for segment in merged["segments"]} == {teacher}
    voice = library.remember_speaker(note["id"], teacher, "Mira")
    known = library.known_voices("fake-voices")[0]
    assert known.id == voice["id"]
    assert np.allclose(known.embedding, unit(0.8, 0.2, 0), atol=1e-5)


def test_a_moved_segment_can_be_told_apart_and_moved_back(library: Library) -> None:
    note = make(library)
    teacher, student = (speaker["id"] for speaker in note["speakers"])
    segment = note["segments"][0]["id"]
    assert not any(segment["moved"] for segment in note["segments"])
    assert library.update_segment(segment, {"speaker_id": student})["moved"] is True
    assert library.update_segment(segment, {"text": "Neu"})["moved"] is True
    with pytest.raises(Conflict):
        library.begin_again(note["id"], language=None, discard_edits=False)
    assert library.update_segment(segment, {"speaker_id": None})["moved"] is True
    assert library.revert_segment(segment)["moved"] is True
    assert library.update_segment(segment, {"speaker_id": teacher})["moved"] is False
    library.begin_again(note["id"], language=None, discard_edits=False)


def test_a_merge_moves_nothing_one_by_one(library: Library) -> None:
    note = make(library)
    teacher, student = (speaker["id"] for speaker in note["speakers"])
    given_away, strayed = note["segments"][0]["id"], note["segments"][1]["id"]
    library.update_segment(strayed, {"speaker_id": None})
    library.update_segment(given_away, {"speaker_id": student})
    merged = library.merge_speakers(note["id"], student, teacher)["segments"]
    assert [(segment["speaker_id"], segment["moved"]) for segment in merged[:2]] == [
        (teacher, False),
        (None, True),
    ]
    assert library.update_segment(strayed, {"speaker_id": teacher})["moved"] is False
    with pytest.raises(Conflict):
        library.begin_again(note["id"], language=None, discard_edits=False)


def test_merging_needs_two_speakers_of_the_same_note(library: Library) -> None:
    first, second = make(library), make(library)
    speaker = first["speakers"][0]["id"]
    with pytest.raises(Invalid):
        library.merge_speakers(first["id"], speaker, speaker)
    with pytest.raises(NotFound):
        library.merge_speakers(first["id"], speaker, second["speakers"][0]["id"])


def test_a_remembered_voice_names_later_notes(library: Library) -> None:
    note = make(library)
    library.update_speaker(note["id"], note["speakers"][1]["id"], {"color": 6})
    voice = library.remember_speaker(note["id"], note["speakers"][1]["id"], " Frau  Lindner ")
    assert (voice["name"], voice["color"], voice["seconds"]) == ("Frau Lindner", 6, 2.0)
    later = make(library, analysis_of(*LESSON.segments, voices={0: voice["id"]}))
    assert [speaker["label"] for speaker in later["speakers"]] == ["Frau Lindner", None]
    assert later["speakers"][0]["color"] == 6


def test_colors_stay_unique_while_the_palette_lasts(library: Library) -> None:
    note = make(library)
    voice = library.remember_speaker(note["id"], note["speakers"][0]["id"], "Frau Lindner")
    crowd = analysis_of(*(spoken(n, n + 1, "Hallo", n) for n in range(10)), voices={5: voice["id"]})
    colors = [speaker["color"] for speaker in make(library, crowd)["speakers"]]
    assert colors[5] == voice["color"]
    assert sorted(colors[:8]) == list(range(8))
    assert all(0 <= color <= 7 for color in colors)


def test_remembering_twice_improves_the_same_voice(library: Library) -> None:
    first = make(library)
    second = make(library, analysis_of(spoken(0, 8, "Hallo"), embeddings={0: unit(0, 1, 0)}))
    one = library.remember_speaker(first["id"], first["speakers"][0]["id"], "Frau Lindner")
    two = library.remember_speaker(second["id"], second["speakers"][0]["id"], "frau lindner")
    assert one["id"] == two["id"]
    assert two["seconds"] == 16.0
    assert np.allclose(library.known_voices("fake-voices")[0].embedding, unit(1, 1, 0), atol=1e-5)


def test_voices_of_another_model_are_not_compared(library: Library) -> None:
    note = make(library, encoder="old-model")
    library.remember_speaker(note["id"], note["speakers"][0]["id"], "Frau Lindner")
    assert library.known_voices("new-model") == []
    newer = make(library, encoder="new-model")
    library.remember_speaker(newer["id"], newer["speakers"][1]["id"], "Frau Lindner")
    assert len(library.list_voices()) == 1
    assert np.allclose(library.known_voices("new-model")[0].embedding, unit(0, 1, 0))


def test_a_speaker_without_voice_print_cannot_be_remembered(library: Library) -> None:
    note_id = library.create_note(title="Live", source="microphone", status="recording")["id"]
    speaker = {"key": "a", "position": 1, "label": None, "color": 0, "voice_id": None}
    library.save_live_segments(
        note_id, [{"key": 1, "start": 0, "end": 1, "text": "Hallo", "speaker": speaker}]
    )
    with pytest.raises(Conflict) as refused:
        library.remember_speaker(note_id, library.note(note_id)["speakers"][0]["id"], "Mira")
    assert refused.value.code == "no_voice_print"


def test_renaming_a_voice_keeps_labels_the_user_chose(library: Library) -> None:
    first = make(library)
    voice = library.remember_speaker(first["id"], first["speakers"][0]["id"], "Lindner")
    second = make(library, analysis_of(*LESSON.segments, voices={0: voice["id"]}))
    library.update_speaker(second["id"], second["speakers"][0]["id"], {"label": "Klassenlehrerin"})
    library.update_voice(voice["id"], {"name": "Frau Lindner"})
    assert library.note_speakers(first["id"])[0]["label"] == "Frau Lindner"
    assert library.note_speakers(second["id"])[0]["label"] == "Klassenlehrerin"


def test_a_new_voice_color_swaps_with_whoever_had_it(library: Library) -> None:
    note = make(library)
    voice = library.remember_speaker(note["id"], note["speakers"][0]["id"], "Frau Lindner")
    library.update_voice(voice["id"], {"color": 4})
    assert [speaker["color"] for speaker in library.note_speakers(note["id"])] == [4, 3]


def test_two_voices_cannot_share_a_name(library: Library) -> None:
    note = make(library)
    library.remember_speaker(note["id"], note["speakers"][0]["id"], "Frau Lindner")
    other = library.remember_speaker(note["id"], note["speakers"][1]["id"], "Mira")
    with pytest.raises(Conflict):
        library.update_voice(other["id"], {"name": "FRAU LINDNER"})


def test_deleting_a_voice_keeps_the_notes(library: Library) -> None:
    note = make(library)
    voice = library.remember_speaker(note["id"], note["speakers"][0]["id"], "Frau Lindner")
    library.delete_voice(voice["id"])
    speaker = library.note_speakers(note["id"])[0]
    assert (speaker["label"], speaker["voice_id"]) == ("Frau Lindner", None)


def test_transcribing_again_keeps_names_colors_and_hidden_speakers(library: Library) -> None:
    note = make(library)
    teacher, student = (speaker["id"] for speaker in note["speakers"])
    library.update_speaker(note["id"], teacher, {"label": "Frau Lindner", "color": 5})
    library.update_speaker(note["id"], student, {"hidden": True})
    again = analysis_of(
        spoken(0.2, 1.5, "Hallo", 2),
        spoken(5.1, 6.9, "Brauchen Pflanzen Licht?", 0),
        spoken(8.0, 12.0, "Ja.", 1),
    )
    library.save_analysis(note["id"], again, encoder="fake-voices")
    speakers = library.note(note["id"])["speakers"]
    assert [(speaker["label"], speaker["hidden"]) for speaker in speakers] == [
        (None, True),
        ("Frau Lindner", False),
        (None, False),
    ]
    assert speakers[1]["color"] == 5
    assert len({speaker["color"] for speaker in speakers}) == 3


def test_clearing_a_label_brings_back_the_number(library: Library) -> None:
    note = make(library)
    speaker = note["speakers"][0]["id"]
    library.update_speaker(note["id"], speaker, {"label": "Mira"})
    assert library.update_speaker(note["id"], speaker, {"label": None})[0]["label"] is None


def test_unsaved_voices_start_at_another_color_in_every_note(library: Library) -> None:
    first, second = make(library), make(library)
    assert [speaker["color"] for speaker in first["speakers"]] == [3, 4]
    assert [speaker["color"] for speaker in second["speakers"]] == [6, 7]


def live(library: Library, *speakers: dict | None) -> int:
    note_id = library.create_note(title="Live", source="microphone", status="processing")["id"]
    places = [(0.0, 4.0), (5.0, 7.0)]
    library.save_live_segments(
        note_id,
        [
            {"key": key, "start": start, "end": end, "text": "Hallo.", "speaker": speaker}
            for key, ((start, end), speaker) in enumerate(zip(places, speakers, strict=False))
        ],
    )
    return note_id


def heard(key: int, voice: dict | None = None) -> dict:
    return {
        "key": key,
        "position": key,
        "label": voice["name"] if voice else None,
        "color": voice["color"] if voice else 5,
        "voice_id": voice["id"] if voice else None,
    }


def labels(note: dict) -> list[tuple]:
    return [(speaker["label"], speaker["voice_id"]) for speaker in note["speakers"]]


def two_voices(library: Library) -> tuple[dict, dict]:
    note = make(library)
    return tuple(
        library.remember_speaker(note["id"], speaker["id"], name)
        for speaker, name in zip(note["speakers"], ("Anna", "Berta"), strict=True)
    )


def test_the_final_pass_corrects_what_the_live_text_took_for_a_known_voice(library: Library) -> None:
    anna, berta = two_voices(library)
    note_id = live(library, heard(1, anna), heard(2))
    library.save_analysis(note_id, analysis_of(*LESSON.segments, voices={0: berta["id"], 1: anna["id"]}))
    assert labels(library.note(note_id)) == [("Berta", berta["id"]), ("Anna", anna["id"])]
    library.save_analysis(note_id, LESSON)
    assert labels(library.note(note_id)) == [(None, None), (None, None)]


@pytest.mark.parametrize("by_hand", ["rename", "remember"])
def test_a_name_given_by_hand_survives_every_pass(library: Library, by_hand: str) -> None:
    anna, _ = two_voices(library)
    note = make(library)
    speaker_id = note["speakers"][0]["id"]
    if by_hand == "rename":
        library.update_speaker(note["id"], speaker_id, {"label": "Carla"})
    else:
        library.remember_speaker(note["id"], speaker_id, "Carla")
    before = labels(library.note(note["id"]))
    for _ in range(2):
        library.save_analysis(note["id"], analysis_of(*LESSON.segments, voices={0: anna["id"]}))
        assert labels(library.note(note["id"])) == before


@pytest.mark.parametrize(("source", "target", "hidden"), [(0, 1, 0), (1, 0, 0), (1, 1, 1), (0, 0, 0)])
def test_merging_hides_only_what_was_hidden_before(
    library: Library, source: int, target: int, hidden: int
) -> None:
    note = make(library)
    first, second = (speaker["id"] for speaker in note["speakers"])
    library.update_speaker(note["id"], first, {"hidden": bool(source)})
    library.update_speaker(note["id"], second, {"hidden": bool(target)})
    merged = library.merge_speakers(note["id"], first, second)
    assert [speaker["hidden"] for speaker in merged["speakers"]] == [bool(hidden)]


def test_another_name_cuts_the_link_to_the_voice(library: Library) -> None:
    anna, _ = two_voices(library)
    note_id = library.create_note(title="Falsch", source="file", status="processing")["id"]
    library.save_analysis(
        note_id, analysis_of(*LESSON.segments, voices={0: anna["id"]}), encoder="fake-voices"
    )
    speaker = library.note(note_id)["speakers"][0]
    assert library.update_speaker(note_id, speaker["id"], {"label": " anna "})[0]["voice_id"] == anna["id"]
    assert library.update_speaker(note_id, speaker["id"], {"label": "Carla"})[0]["voice_id"] is None
    library.update_voice(anna["id"], {"color": (speaker["color"] + 1) % 8})
    assert library.note(note_id)["speakers"][0]["color"] == speaker["color"]
    carla = library.remember_speaker(note_id, speaker["id"], "Carla")
    assert carla["id"] != anna["id"]
    assert labels(library.note(note_id))[0] == ("Carla", carla["id"])


def test_taking_a_name_away_cuts_the_link_too(library: Library) -> None:
    note = make(library)
    library.remember_speaker(note["id"], note["speakers"][0]["id"], "Anna")
    speakers = library.update_speaker(note["id"], note["speakers"][0]["id"], {"label": None})
    assert (speakers[0]["label"], speakers[0]["voice_id"]) == (None, None)


def lesson_with_a_short_reply(speaker: int | None) -> Analysis:
    return analysis_of(
        spoken(0.0, 20.0, "Heute geht es um Licht.", 0),
        spoken(21.0, 22.0, "Zellteilung.", speaker),
        spoken(30.0, 40.0, "Brauchen Pflanzen Licht?", 1),
    )


@pytest.mark.parametrize("encoder", ["fake-voices", "newer-voices"])
def test_a_named_voice_with_a_single_word_survives_a_new_transcription(
    library: Library, encoder: str
) -> None:
    note = make(library, analysis=lesson_with_a_short_reply(2))
    emma = note["speakers"][2]
    library.update_speaker(note["id"], emma["id"], {"label": "Emma"})
    for _ in range(2):
        library.save_analysis(note["id"], lesson_with_a_short_reply(None), encoder=encoder)
        again = library.note(note["id"])
        kept = again["speakers"][2]
        assert (kept["label"], kept["position"], kept["color"]) == ("Emma", 3, emma["color"])
        assert kept["seconds"] == emma["seconds"]
        assert [segment["speaker_id"] for segment in again["segments"]] == [
            again["speakers"][0]["id"],
            kept["id"],
            again["speakers"][1]["id"],
        ]
        assert not any(segment["moved"] for segment in again["segments"])
        assert library.voice_print_model(note["id"], kept["id"]) == "fake-voices"


def test_a_short_voice_without_a_name_is_not_brought_back(library: Library) -> None:
    note = make(library, analysis=lesson_with_a_short_reply(2))
    library.save_analysis(note["id"], lesson_with_a_short_reply(None), encoder="fake-voices")
    again = library.note(note["id"])
    assert len(again["speakers"]) == 2
    assert again["segments"][1]["speaker_id"] is None


def test_what_only_a_short_voice_said_stays_hidden_after_a_new_transcription(library: Library) -> None:
    note = make(library, analysis=lesson_with_a_short_reply(2))
    library.update_speaker(note["id"], note["speakers"][2]["id"], {"hidden": True})
    library.save_analysis(note["id"], lesson_with_a_short_reply(None), encoder="fake-voices")
    assert "Zellteilung" not in library.note_summary(note["id"])["preview"]
    assert [speaker["hidden"] for speaker in library.note(note["id"])["speakers"]] == [False, False, True]


def test_hearing_one_voice_does_not_bring_back_every_splinter(library: Library) -> None:
    note = make(library, analysis=lesson_with_a_short_reply(2))
    library.focus_speaker(note["id"], note["speakers"][0]["id"], True)
    library.save_analysis(note["id"], lesson_with_a_short_reply(None), encoder="fake-voices")
    assert "Zellteilung" not in library.note_summary(note["id"])["preview"]
    assert [speaker["hidden"] for speaker in library.note(note["id"])["speakers"]] == [False, True]


def test_a_saved_voice_found_elsewhere_is_not_listed_twice(library: Library) -> None:
    note = make(library, analysis=lesson_with_a_short_reply(2))
    emma = library.remember_speaker(note["id"], note["speakers"][2]["id"], "Emma")
    again = analysis_of(
        spoken(0.0, 20.0, "Heute geht es um Licht.", 0),
        spoken(21.0, 22.0, "Zellteilung.", None),
        spoken(30.0, 40.0, "Brauchen Pflanzen Licht?", 1),
        voices={1: emma["id"]},
    )
    library.save_analysis(note["id"], again, encoder="fake-voices")
    found = library.note(note["id"])
    assert labels(found) == [(None, None), ("Emma", emma["id"])]
    assert [segment["speaker_id"] for segment in found["segments"][1:]] == [found["speakers"][1]["id"]] * 2
