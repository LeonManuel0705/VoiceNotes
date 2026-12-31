from __future__ import annotations

from itertools import pairwise

import numpy as np
import pytest

from voicenotes.speakers.clustering import agglomerate, join_similar, smoothest_path
from voicenotes.speakers.diarise import separate
from voicenotes.speakers.tracker import SpeakerTracker
from voicenotes.speakers.voices import recognise
from voicenotes.types import SAMPLE_RATE, KnownVoice, Region

PITCHES = (200, 330, 470, 610, 790, 1010)
TEACHER, STUDENT, OTHER = 0, 1, 2


class PitchEncoder:
    name = "pitch"
    dimension = len(PITCHES)

    def load(self) -> None:
        pass

    def unload(self) -> None:
        pass

    def embed(self, clips) -> np.ndarray:
        vectors = np.zeros((len(clips), self.dimension), dtype=np.float32)
        for row, clip in enumerate(clips):
            time = np.arange(clip.size) / SAMPLE_RATE
            for column, pitch in enumerate(PITCHES):
                vectors[row, column] = np.abs(np.mean(clip * np.exp(-2j * np.pi * pitch * time)))
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


class Scene:
    def __init__(self) -> None:
        self.rng = np.random.default_rng(0)
        self.parts: list[np.ndarray] = []
        self.regions: list[Region] = []
        self.truth: list[tuple[float, float, int]] = []
        self.now = 0.0

    def say(self, *turns: tuple[int, float], pause: float = 0.5) -> Scene:
        begin = self.now
        for who, seconds in turns:
            time = np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
            voice = 0.2 * np.sin(2 * np.pi * PITCHES[who] * time)
            fade = np.minimum(1.0, np.minimum(time, time[::-1]) / 0.05)
            self.parts.append(voice * fade + self.rng.normal(0, 0.02, time.size))
            self.truth.append((self.now, self.now + seconds, who))
            self.now += seconds
        self.regions.append(Region(begin, self.now))
        self.parts.append(np.zeros(int(pause * SAMPLE_RATE)))
        self.now += pause
        return self

    @property
    def audio(self) -> np.ndarray:
        return np.concatenate(self.parts).astype(np.float32)

    def separate(self, voices=()):
        return separate(self.audio, self.regions, PitchEncoder(), voices)


def voice(who: int, number: int) -> KnownVoice:
    embedding = np.zeros(len(PITCHES), dtype=np.float32)
    embedding[who] = 1
    return KnownVoice(number, f"Voice {number}", embedding)


def test_a_question_between_two_explanations_gets_its_own_speaker():
    scene = (
        Scene().say((TEACHER, 12)).say((STUDENT, 3)).say((TEACHER, 20)).say((STUDENT, 2.5)).say((TEACHER, 5))
    )
    turns, speakers = scene.separate()
    assert [turn.speaker for turn in turns] == [0, 1, 0, 1, 0]
    assert [speaker.index for speaker in speakers] == [0, 1]
    assert speakers[0].seconds == pytest.approx(37, abs=0.2)
    assert speakers[1].seconds == pytest.approx(5.5, abs=0.2)
    assert speakers[0].embedding.argmax() == TEACHER
    for turn, (start, end, _) in zip(turns, scene.truth, strict=True):
        assert (turn.start, turn.end) == pytest.approx((start, end), abs=0.05)


def test_a_change_without_a_pause_lands_close_to_the_right_moment():
    scene = Scene().say((TEACHER, 10), (STUDENT, 6), (TEACHER, 8))
    turns, _ = scene.separate()
    assert [turn.speaker for turn in turns] == [0, 1, 0]
    assert [turn.end for turn in turns[:2]] == pytest.approx([10, 16], abs=0.4)
    for before, after in pairwise(turns):
        assert before.end == after.start


def test_speakers_are_numbered_by_speaking_time():
    scene = Scene().say((OTHER, 3)).say((STUDENT, 8)).say((TEACHER, 15))
    turns, speakers = scene.separate()
    assert [turn.speaker for turn in turns] == [2, 1, 0]
    assert [round(speaker.seconds) for speaker in speakers] == [15, 8, 3]


def test_a_cough_does_not_become_a_person():
    scene = (
        Scene().say((TEACHER, 15)).say((OTHER, 0.5)).say((TEACHER, 10)).say((OTHER, 1.0)).say((TEACHER, 5))
    )
    turns, speakers = scene.separate()
    assert len(speakers) == 1
    assert {turn.speaker for turn in turns} == {0}


def test_students_who_only_give_short_answers_become_speakers():
    scene = Scene()
    for _ in range(4):
        scene.say((TEACHER, 9)).say((STUDENT, 1.3)).say((TEACHER, 9)).say((OTHER, 1.4))
    turns, speakers = scene.separate()
    assert [turn.speaker for turn in turns] == [0, 2, 0, 1] * 4
    assert len(speakers) == 3


def test_short_clips_need_less_likeness_than_long_ones():
    vectors = np.array([[1, 0], [0.5, 0.75**0.5]], dtype=np.float32)
    assert agglomerate(vectors, np.array([1.5, 1.5])).tolist() == [0, 0]
    assert len(set(agglomerate(vectors, np.array([15.0, 15.0])).tolist())) == 2


def at_angle(likeness: float) -> list[float]:
    return [likeness, (1 - likeness**2) ** 0.5]


@pytest.mark.parametrize(
    ("seconds", "people"),
    [((60, 50), 2), ((600, 50), 1), ((60, 5), 1), ((12, 10), 1)],
)
def test_two_long_voices_of_similar_length_have_to_be_more_alike(seconds, people):
    vectors = np.array([[1, 0], at_angle(0.74)], dtype=np.float32)
    joined = join_similar(vectors, np.array([0, 1]), np.array(seconds, dtype=np.float32))
    assert len(set(joined.tolist())) == people


def test_two_long_pieces_of_one_voice_become_one_speaker():
    vectors = np.array([[1, 0], at_angle(0.85)], dtype=np.float32)
    assert join_similar(vectors, np.array([0, 1]), np.array([60, 50])).tolist() == [0, 0]


def scattered(centre: list[float], scatter: float, count: int) -> np.ndarray:
    noise = np.random.default_rng(count).normal(size=(count, 64))
    noise *= scatter / np.linalg.norm(noise, axis=1, keepdims=True)
    vectors = np.hstack([np.tile(centre, (count, 1)), noise])
    return (vectors / np.linalg.norm(vectors, axis=1, keepdims=True)).astype(np.float32)


@pytest.mark.parametrize(("scatter", "people"), [(0.2, 2), (1.2, 1)])
def test_a_long_voice_only_joins_when_its_moments_fit_as_well_as_the_others(scatter, people):
    vectors = np.vstack([scattered([1, 0], scatter, 400), scattered(at_angle(0.72), scatter, 30)])
    labels = np.repeat([0, 1], [400, 30])
    joined = join_similar(vectors, labels, np.full(430, 1.5, dtype=np.float32))
    assert len(set(joined.tolist())) == people


def test_students_who_sound_alike_do_not_pull_each_other_into_one_voice():
    angles = np.deg2rad([0, 41, 82])
    vectors = np.stack([np.cos(angles), np.sin(angles)], axis=1).astype(np.float32)
    assert join_similar(vectors, np.array([0, 1, 2]), np.array([60, 50, 40])).tolist() == [0, 1, 2]


def test_only_short_answers_still_give_a_speaker():
    _, speakers = Scene().say((TEACHER, 0.6)).say((TEACHER, 0.5)).separate()
    assert len(speakers) == 1
    assert speakers[0].seconds == pytest.approx(1.1, abs=0.01)


def test_no_speech_means_no_speakers():
    assert separate(np.zeros(SAMPLE_RATE, dtype=np.float32), [], PitchEncoder(), ()) == ([], [])


def test_short_pauses_of_one_speaker_are_one_turn_and_long_ones_are_not():
    scene = Scene().say((TEACHER, 4), pause=0.4).say((TEACHER, 4), pause=3).say((TEACHER, 4))
    turns, _ = scene.separate()
    assert [(round(turn.start), round(turn.end)) for turn in turns] == [(0, 8), (11, 15)]


def test_a_saved_voice_is_recognised_and_a_stranger_is_not():
    scene = Scene().say((TEACHER, 12)).say((STUDENT, 6))
    _, speakers = scene.separate([voice(OTHER, 5), voice(STUDENT, 9)])
    assert [speaker.voice_id for speaker in speakers] == [None, 9]
    assert speakers[1].similarity > 0.9


def test_a_voice_belongs_to_the_most_similar_speaker_only():
    centres = np.array([[0.8, 0.6, 0], [0.6, 0, 0.8]], dtype=np.float32)
    matches = recognise(centres, [KnownVoice(3, "A", np.array([5.0, 0, 0], dtype=np.float32))])
    assert list(matches) == [0]
    assert matches[0].similarity == pytest.approx(0.8)


def test_two_parts_that_are_certainly_one_voice_share_it():
    centres = np.array([[0.9, 0.436, 0], [0.9, 0, 0.436]], dtype=np.float32)
    matches = recognise(centres, [KnownVoice(3, "A", np.array([1.0, 0, 0], dtype=np.float32))])
    assert {match.voice.id for match in matches.values()} == {3}
    assert len(matches) == 2


def test_two_hours_of_windows_are_clustered_quickly():
    rng = np.random.default_rng(0)
    centres = rng.normal(size=(5, 64))

    class Instant:
        name = "instant"
        dimension = 64

        def embed(self, clips):
            who = np.array([int(clip[0]) for clip in clips])
            vectors = centres[who] + rng.normal(0, 1.2, (len(clips), 64))
            return (vectors / np.linalg.norm(vectors, axis=1, keepdims=True)).astype(np.float32)

    who = rng.choice(5, 1000, p=[0.7, 0.1, 0.1, 0.05, 0.05])
    audio = np.repeat(who, 7 * SAMPLE_RATE).astype(np.float32)
    regions = [Region(index * 7.0, index * 7.0 + 6.5) for index in range(1000)]
    _, speakers = separate(audio, regions, Instant(), ())
    assert len(speakers) == 5


def test_one_odd_moment_does_not_switch_the_speaker():
    scores = np.tile([0.6, 0.2], (9, 1))
    scores[4] = [0.35, 0.5]
    assert smoothest_path(scores, np.full(9, 0.25)).tolist() == [0] * 9
    scores[4:7] = [0.1, 0.6]
    assert smoothest_path(scores, np.full(9, 0.25)).tolist() == [0, 0, 0, 0, 1, 1, 1, 0, 0]


def test_the_tracker_keeps_its_first_guess_about_a_short_answer():
    scene = Scene().say((TEACHER, 6)).say((STUDENT, 4)).say((OTHER, 1.0)).say((TEACHER, 0.3))
    tracker = SpeakerTracker(PitchEncoder(), [])
    turns = tracker.follow(scene.audio, scene.regions)
    assert turns[0].speaker == 1
    assert turns[1].speaker == 2
    assert len(turns) == 4
    assert max(turn.speaker for turn in turns) == 2


def test_the_tracker_notices_students_who_only_give_short_answers():
    scene = Scene()
    for _ in range(3):
        scene.say((TEACHER, 9)).say((STUDENT, 1.3)).say((OTHER, 1.4))
    turns = SpeakerTracker(PitchEncoder(), []).follow(scene.audio, scene.regions)
    assert [turn.speaker for turn in turns] == [1, 2, 3] * 3


def test_the_tracker_starts_with_the_given_colour_and_recognises_later():
    scene = Scene().say((STUDENT, 3)).say((TEACHER, 3)).say((OTHER, 3))
    saved = KnownVoice(4, "Frau Post", voice(TEACHER, 4).embedding, color=6)
    tracker = SpeakerTracker(PitchEncoder(), [saved], first_color=7)
    tracker.follow(scene.audio, scene.regions)
    assert [tracker.speaker(key)["color"] for key in (1, 2, 3)] == [7, 6, 0]
    assert [tracker.speaker(key)["label"] for key in (1, 2, 3)] == [None, "Frau Post", None]
    assert tracker.speaker(2)["voice_id"] == 4


def test_more_speakers_than_colours_still_work():
    encoder = PitchEncoder()
    tracker = SpeakerTracker(encoder, [])
    directions = np.eye(12, dtype=np.float32)
    encoder.embed = lambda clips: directions[[int(clip[0]) for clip in clips]]
    audio = np.repeat(np.arange(12), 3 * SAMPLE_RATE).astype(np.float32)
    tracker.follow(audio, [Region(index * 3.0, index * 3.0 + 3) for index in range(12)])
    colors = [tracker.speaker(key)["color"] for key in range(1, 13)]
    assert colors[:8] == list(range(8))
    assert all(0 <= color < 8 for color in colors)
