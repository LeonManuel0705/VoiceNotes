from __future__ import annotations

import pytest
from conftest import analysis_of, names, spoken

from voicenotes.store import Library
from voicenotes.store.search import SNIPPET_LENGTH


def add(library: Library, title: str, *sentences: str) -> int:
    note_id = library.create_note(title=title, source="file", status="processing")["id"]
    segments = [spoken(place * 10, place * 10 + 5, text, place % 2) for place, text in enumerate(sentences)]
    library.save_analysis(note_id, analysis_of(*segments))
    return note_id


@pytest.mark.parametrize(
    "query",
    [
        '"',
        '""',
        "'",
        "*",
        "-",
        "a OR",
        "NOT x",
        "(",
        "AND",
        "title:",
        "^x",
        "a\x00b",
        "{x}",
        "+",
        "...",
        "💥",
        "%",
        "_",
    ],
)
def test_no_input_is_a_syntax_error(library: Library, query: str) -> None:
    add(library, "Physik", "Der Strom fließt.")
    assert isinstance(library.list_notes(query=query), list)


@pytest.mark.parametrize(
    ("query", "found"),
    [
        ("fotosyn", True),
        ("FOTOSYNTHESE", True),
        ("grun", True),
        ("grün", True),
        ("grün", True),
        ("CO2-Gehalt", True),
        ("gehalt co2", True),
        ('"grüne Blätter"', True),
        ("blätter erde", True),
        ("blätter mond", False),
        ("foto grüne", True),
        ("synthese", True),
        ("stoff erd", True),
        ("ät", False),
        ("b", True),
        ("x", False),
        ("biologie sauer", True),
    ],
)
def test_every_word_has_to_match(library: Library, query: str, found: bool) -> None:
    add(
        library,
        "Biologie",
        "Fotosynthese braucht grüne Blätter.",
        "Der CO2-Gehalt der Erde.",
        "Sauerstoff entsteht.",
    )
    assert bool(library.list_notes(query=query)) is found


def test_a_query_of_spaces_shows_everything_and_of_signs_nothing(library: Library) -> None:
    add(library, "Biologie", "Text.")
    assert len(library.list_notes(query="   ")) == 1
    assert library.list_notes(query="?!") == []


def test_matches_lead_to_the_segment(library: Library) -> None:
    note_id = add(
        library, "Biologie", "Guten Morgen.", "Die Zelle atmet.", "Pause.", "Jede Zelle teilt sich."
    )
    segments = library.note(note_id)["segments"]
    matches = library.list_notes(query="zelle")[0]["matches"]
    assert [match["segment_id"] for match in matches] == [segments[1]["id"], segments[3]["id"]]
    assert [match["start"] for match in matches] == [10.0, 30.0]
    assert matches[0]["snippet"] == "Die Zelle atmet."


def test_segments_with_all_words_win_over_partial_ones(library: Library) -> None:
    add(library, "Biologie", "Die Zelle.", "Die Atmung.", "Die Atmung der Zelle.")
    assert names(library.list_notes(query="zelle atmung")[0]["matches"], "snippet") == [
        "Die Atmung der Zelle."
    ]
    assert len(library.list_notes(query="biologie zelle")[0]["matches"]) == 2


def test_a_title_match_needs_no_segment(library: Library) -> None:
    add(library, "Weimarer Republik", "Text.")
    assert library.list_notes(query="weimar")[0]["matches"] == []


def test_long_segments_become_a_snippet_around_the_word(library: Library) -> None:
    add(library, "Lang", f"{'davor ' * 60}Mitochondrium {'danach ' * 60}")
    snippet = library.list_notes(query="mitochondrium")[0]["matches"][0]["snippet"]
    assert "Mitochondrium" in snippet
    assert snippet.startswith("… ") and snippet.endswith(" …")
    assert len(snippet) <= SNIPPET_LENGTH + 4


def test_hidden_speakers_stay_searchable(library: Library) -> None:
    note_id = add(library, "Biologie", "Lehrerin spricht.", "Schüler fragt nach Osmose.")
    student = library.note(note_id)["speakers"][1]["id"]
    library.update_speaker(note_id, student, {"hidden": True})
    assert len(library.list_notes(query="osmose")[0]["matches"]) == 1


def test_edits_and_new_titles_are_found_at_once(library: Library) -> None:
    note_id = add(library, "Biologie", "Die Zele atmet.")
    segment = library.note(note_id)["segments"][0]["id"]
    library.update_segment(segment, {"text": "Die Zelle atmet."})
    library.update_note(note_id, {"title": "Zytologie"})
    assert library.list_notes(query="zele") == []
    assert len(library.list_notes(query="zelle")[0]["matches"]) == 1
    assert library.list_notes(query="biologie") == []
    assert names(library.list_notes(query="zytologie")) == ["Zytologie"]


def test_search_respects_folder_tag_and_trash(library: Library) -> None:
    folder = library.create_folder("Bio")["id"]
    inside, outside = add(library, "Innen", "Zelle"), add(library, "Außen", "Zelle")
    library.update_note(inside, {"folder_id": folder, "tags": ["Klausur"]})
    assert names(library.list_notes(query="zelle", folder_id=folder)) == ["Innen"]
    assert names(library.list_notes(query="zelle", tag="klausur")) == ["Innen"]
    library.delete_note(outside)
    assert names(library.list_notes(query="zelle")) == ["Innen"]


def test_title_matches_rank_first(library: Library) -> None:
    add(library, "Osmose", "Etwas anderes.")
    add(library, "Physik", "Einmal kurz Osmose erwähnt.")
    assert names(library.list_notes(query="osmose")) == ["Osmose", "Physik"]


def test_a_new_transcription_replaces_the_old_words(library: Library) -> None:
    note_id = add(library, "Biologie", "Alte Wörter.")
    library.save_analysis(note_id, analysis_of(spoken(0, 2, "Neue Wörter.")))
    assert library.list_notes(query="alte") == []
    assert len(library.list_notes(query="neue")) == 1
    with library.database.write() as connection:
        for table in ("segment_search", "segment_fragments", "title_fragments"):
            connection.execute(f"INSERT INTO {table} ({table}, rank) VALUES ('integrity-check', 1)")


def test_snippets_find_words_with_accents(library: Library) -> None:
    add(library, "Lang", f"{'davor ' * 60}Überraschung {'danach ' * 60}")
    assert "Überraschung" in library.list_notes(query="uberrasch")[0]["matches"][0]["snippet"]


@pytest.mark.parametrize(
    ("query", "word"),
    [
        ("synthese", "Photosynthese"),
        ("krise", "Weltwirtschaftskrise"),
        ("WIRTSCHAFT", "Weltwirtschaftskrise"),
        ("verhältnis", "Größenverhältnisse"),
        ("verhaltnis", "Größenverhältnisse"),
        ("größe", "Körpergröße"),
        ("atmung", "Zellatmung"),
        ("prüfung", "Abiturprüfung"),
        ("ordnung", "Rechtsschutzversicherungsverordnung"),
        ("U\u0308bung", "Hausübung"),
        ("welt krise", "Weltwirtschaftskrise"),
    ],
)
def test_words_inside_german_compounds_are_found(library: Library, query: str, word: str) -> None:
    add(library, "Stunde", "Guten Morgen zusammen.", f"Heute geht es um {word} und mehr.")
    add(library, "Andere", "Hier steht etwas anderes.")
    found = library.list_notes(query=query)
    assert names(found) == ["Stunde"]
    assert [match["start"] for match in found[0]["matches"]] == [10.0]


def test_every_word_has_to_match_inside_compounds_too(library: Library) -> None:
    add(library, "Biologie", "Die Photosynthese.", "Die Zellatmung.")
    assert len(library.list_notes(query="synthese atmung")) == 1
    assert library.list_notes(query="synthese krise") == []


def test_compounds_in_titles_are_found_after_a_rename(library: Library) -> None:
    note_id = add(library, "Weltwirtschaftskrise", "Text.")
    assert names(library.list_notes(query="krise")) == ["Weltwirtschaftskrise"]
    library.update_note(note_id, {"title": "Inflation"})
    assert library.list_notes(query="krise") == []
    library.erase_note(note_id)
    assert library.list_notes(query="inflation") == []


def test_word_starts_rank_before_words_inside(library: Library) -> None:
    add(library, "Erste", "Die Krisenjahre der Republik.")
    add(library, "Zweite", "Die Weltwirtschaftskrise. Die Weltwirtschaftskrise. Die Weltwirtschaftskrise.")
    assert names(library.list_notes(query="krise")) == ["Erste", "Zweite"]


def test_the_best_segment_comes_first(library: Library) -> None:
    add(library, "Geschichte", "Die Weltwirtschaftskrise.", "Eine Finanzkrise.", "Die Krise beginnt.")
    matches = library.list_notes(query="krise")[0]["matches"]
    assert [match["start"] for match in matches] == [20.0, 0.0, 10.0]


def test_a_snippet_shows_the_hit_inside_a_compound(library: Library) -> None:
    add(library, "Lang", f"{'davor ' * 60}Weltwirtschaftskrise {'danach ' * 60}")
    snippet = library.list_notes(query="krise")[0]["matches"][0]["snippet"]
    assert "Weltwirtschaftskrise" in snippet


def test_a_snippet_prefers_the_word_start(library: Library) -> None:
    add(library, "Lang", f"Weltwirtschaftskrise {'danach ' * 60}Krise {'Ende ' * 40}")
    assert " Krise " in library.list_notes(query="krise")[0]["matches"][0]["snippet"]


@pytest.mark.parametrize(
    ("query", "word", "found"),
    [
        ("strasse", "Straße", True),
        ("Straße", "Strasse", True),
        ("STRASSE", "Hauptstraße", True),
        ("straße", "STRAẞE", True),
        ("grösse", "Größe", True),
        ("groesse", "Größe", True),
        ("groesse", "Körpergröße", True),
        ("uebung", "Hausübung", True),
        ("aepfel", "Äpfel", True),
        ("poesie", "Poesie", True),
        ("한국어", "한국어", True),
        ("район", "Район", True),
        ("aß", "aß", True),
        ("aß", "Wasser", False),
        ("neue", "Neun", False),
        ("quelle", "Qualle", False),
        ("steuer", "Steurung", False),
    ],
)
def test_other_spellings_of_umlauts_and_sharp_s(library: Library, query: str, word: str, found: bool) -> None:
    add(library, "Stunde", "Guten Morgen.", f"Hier steht {word} im Text.")
    notes = library.list_notes(query=query)
    assert bool(notes) is found
    if found:
        assert [match["start"] for match in notes[0]["matches"]] == [10.0]


def test_sharp_s_in_titles_survives_a_rename(library: Library) -> None:
    note_id = add(library, "Straßenbau", "Text.")
    assert names(library.list_notes(query="strassen")) == ["Straßenbau"]
    library.update_note(note_id, {"title": "Größen"})
    assert library.list_notes(query="strassen") == []
    assert names(library.list_notes(query="groessen")) == ["Größen"]


def test_a_snippet_finds_the_hit_behind_many_sharp_s(library: Library) -> None:
    add(library, "Lang", f"{'Fuß ' * 90}Hauptstraße {'danach ' * 60}")
    assert "Hauptstraße" in library.list_notes(query="strasse")[0]["matches"][0]["snippet"]
