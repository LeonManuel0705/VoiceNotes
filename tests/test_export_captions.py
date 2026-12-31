import random
import re
from itertools import pairwise

from test_export import make_note, segment, speaker

from voicenotes.export import render
from voicenotes.export.captions import build_cues, timed_words

SPOKEN = (
    "Also gut, wir haben heute viel vor. Die Zelle besteht aus einem Kern, dem Zytoplasma und einer Membran, "
    "die alles zusammenhält und schützt. Was passiert, wenn man sie in Salzwasser legt? Genau, sie schrumpft."
)
ADDRESS = "https://www.example.org/ein/sehr/langer/pfad/der/nicht/passt/und/noch/weiter/geht.html"


def cues_of(*segments, speakers=None):
    return build_cues(make_note(segments=list(segments), speakers=speakers or [speaker(1), speaker(2)]))


def assert_readable(cues):
    for cue in cues:
        assert 1 <= len(cue.lines) <= 2
        assert all(0 < len(line) <= 42 for line in cue.lines)
        assert cue.end - cue.start >= 1000
    for before, after in pairwise(cues):
        assert before.end <= after.start


def test_captions_break_at_sentences_and_commas():
    lines = [cue.lines for cue in cues_of(segment(0, 101, SPOKEN))]
    assert lines == [
        ("Also gut, wir haben heute viel vor.",),
        ("Die Zelle besteht aus einem Kern,",),
        ("dem Zytoplasma und einer Membran,", "die alles zusammenhält und schützt."),
        ("Was passiert,", "wenn man sie in Salzwasser legt?"),
        ("Genau, sie schrumpft.",),
    ]


def test_caption_times_follow_the_words():
    first, second, *_ = cues_of(segment(0, 101, SPOKEN))
    assert first.start == 0
    assert second.start == 3500


def test_quick_replies_share_one_caption():
    cues = cues_of(segment(1, 101, "Ja.", start=1.0), segment(2, 102, "Nein.", start=1.5))
    assert [cue.lines for cue in cues] == [("- Ja.", "- Nein.")]
    assert_readable(cues)


def test_edited_text_keeps_the_times_of_unchanged_words():
    edited = segment(0, 101, "Die Zelle hat ein Kern und mehr") | {
        "text": "Die Zelle hat einen Kern mehr noch"
    }
    words = {word.text: (word.start, word.end) for word in timed_words(edited)}
    assert words["Kern"] == (2.0, 2.4)
    assert words["einen"] == (1.5, 1.9)
    assert words["mehr"] == (3.0, 3.4)
    assert words["noch"][0] >= 3.4


def test_segment_without_word_times_is_spread_evenly():
    plain = segment(0, 101, SPOKEN) | {"words": []}
    assert_readable(cues_of(plain))


def test_random_captions_are_readable_and_complete():
    chance = random.Random(5)
    vocabulary = [*SPOKEN.split(), "Donaudampfschifffahrtsgesellschaftskapitänsmütze", ADDRESS, "a", "."]
    for _ in range(150):
        segments, moment = [], 0.0
        for number in range(chance.randint(1, 8)):
            text = " ".join(chance.choices(vocabulary, k=chance.randint(1, 40)))
            made = segment(number, chance.choice([101, 102, None]), text, start=moment)
            for word in made["words"]:
                word[1] = word[0] + chance.choice([0.0, 0.1, 0.4])
            segments.append(made)
            moment = made["words"][-1][1] + chance.choice([-0.3, 0.0, 0.1, 2.0])
        cues = cues_of(*segments)
        assert_readable(cues)
        shown = "".join(re.sub(r"^- ", "", line) for cue in cues for line in cue.lines)
        said = "".join(item["text"] for item in segments)
        assert shown.replace(" ", "") == said.replace(" ", "")


def test_subtitle_files():
    note = make_note(
        speakers=[speaker(1, "Tom & <Co>"), speaker(2)],
        segments=[segment(1, 101, "Größe --> 5 < 6 & mehr."), segment(400, 102, "Ende.")],
    )
    srt = render(note, "srt")[0].decode()
    assert srt == (
        "1\n00:00:10,000 --> 00:00:13,400\nGröße -> 5 < 6 & mehr.\n\n"
        "2\n01:06:40,000 --> 01:06:41,000\nEnde.\n"
    )
    vtt = render(note, "vtt")[0].decode()
    assert vtt.startswith("WEBVTT\n\n00:00:10.000 --> 00:00:13.400\n")
    assert "<v Tom &amp; &lt;Co&gt;>Größe --&gt; 5 &lt; 6 &amp; mehr." in vtt
    assert vtt.endswith("01:06:40.000 --> 01:06:41.000\n<v Stimme 2>Ende.\n")
