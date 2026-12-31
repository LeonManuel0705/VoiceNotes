from __future__ import annotations

import itertools

import numpy as np
import pytest

from voicenotes.audio.vad import FRAME, FRAME_SECONDS, UtteranceSplitter, find_speech, quietest_frame
from voicenotes.types import SAMPLE_RATE

LOUD = 0.2


def by_loudness(samples: np.ndarray) -> np.ndarray:
    frames = samples.reshape(-1, FRAME)
    return np.minimum(np.sqrt(np.mean(frames**2, axis=1)) / LOUD, 1.0)


def spoken(seconds: float, level: float = LOUD) -> np.ndarray:
    return np.resize(np.array([level, -level], dtype=np.float32), int(seconds * SAMPLE_RATE))


def silent(seconds: float) -> np.ndarray:
    return np.zeros(int(seconds * SAMPLE_RATE), dtype=np.float32)


def split(audio: np.ndarray, block: int = 1600, longest: float = 20.0):
    splitter = UtteranceSplitter(by_loudness, longest)
    finished = []
    for start in range(0, audio.size, block):
        finished += splitter.push(audio[start : start + block])
    return finished + splitter.flush()


def test_speech_is_found_where_it_is():
    audio = np.concatenate([silent(1), spoken(2), silent(1), spoken(1.5), silent(1)])
    regions = find_speech(audio, by_loudness)
    assert [(region.start, region.end) for region in regions] == [
        pytest.approx((0.9, 3.1), abs=0.05),
        pytest.approx((3.9, 5.6), abs=0.05),
    ]


def test_a_short_breath_does_not_split_and_a_click_is_not_speech():
    audio = np.concatenate(
        [silent(1), spoken(1), silent(0.15), spoken(1), silent(1), spoken(0.06), silent(1)]
    )
    assert len(find_speech(audio, by_loudness)) == 1


def test_regions_stay_inside_the_file_and_never_overlap():
    audio = np.concatenate([spoken(1), silent(0.3), spoken(1), silent(0.3), spoken(1.01)])
    regions = find_speech(audio, by_loudness)
    assert regions[0].start == 0
    assert regions[-1].end == pytest.approx(audio.size / SAMPLE_RATE)
    for before, after in itertools.pairwise(regions):
        assert before.end <= after.start + 1e-9


@pytest.mark.parametrize("audio", [silent(0), silent(0.001), silent(5)])
def test_silence_has_no_speech(audio):
    assert find_speech(audio) == []


def test_the_bundled_detector_ignores_noise():
    rng = np.random.default_rng(0)
    assert find_speech(rng.normal(0, 0.05, 20 * SAMPLE_RATE).astype(np.float32)) == []


@pytest.mark.parametrize("block", [160, 1600, 1601, 48_000])
def test_a_pause_ends_an_utterance_whatever_the_block_size(block):
    audio = np.concatenate([silent(2), spoken(2), silent(1), spoken(3), silent(1)])
    first, second = split(audio, block)
    assert first.start <= 2 <= 4 <= first.end
    assert second.start <= 5 <= 8 <= second.end + 1e-6
    assert first.end <= second.start + 1e-9


def test_the_utterance_carries_exactly_its_part_of_the_recording():
    rng = np.random.default_rng(1)
    audio = np.concatenate([silent(1), spoken(2), silent(1), spoken(2), silent(1)])
    audio = audio + rng.normal(0, 0.001, audio.size).astype(np.float32)
    for utterance in split(audio):
        start = round(utterance.start * SAMPLE_RATE)
        np.testing.assert_array_equal(utterance.audio, audio[start : start + utterance.audio.size])


def test_the_last_words_come_out_at_the_end():
    audio = np.concatenate([silent(1), spoken(1.234)])
    (last,) = split(audio)
    assert last.end >= audio.size / SAMPLE_RATE


def test_endless_talk_is_cut_at_the_quietest_point_without_a_gap():
    talk = np.concatenate(
        [spoken(14), spoken(0.2, LOUD * 0.75), spoken(20), spoken(0.2, LOUD * 0.75), spoken(9)]
    )
    utterances = split(talk)
    assert all(utterance.seconds <= 20.05 for utterance in utterances)
    assert utterances[0].end == pytest.approx(14.1, abs=0.15)
    for before, after in itertools.pairwise(utterances):
        assert after.start == pytest.approx(before.end)
    assert utterances[0].start == 0
    assert utterances[-1].end >= talk.size / SAMPLE_RATE


def test_after_long_talk_a_short_pause_is_enough():
    audio = np.concatenate([spoken(17), silent(0.4), spoken(2), silent(0.4), spoken(2), silent(1)])
    assert [round(utterance.end) for utterance in split(audio)] == [17, 22]


def test_nothing_spoken_is_lost_in_a_random_conversation():
    rng = np.random.default_rng(3)
    parts = []
    for _ in range(60):
        parts += [spoken(rng.uniform(0.3, 9), rng.uniform(0.12, 0.3)), silent(rng.uniform(0.05, 1.5))]
    audio = np.concatenate(parts)
    covered = np.zeros(audio.size + SAMPLE_RATE, dtype=int)
    for utterance in split(audio, 1000):
        start = round(utterance.start * SAMPLE_RATE)
        covered[start : start + utterance.audio.size] += 1
    assert covered.max() == 1
    assert covered[: audio.size][audio != 0].min() == 1


def test_running_shows_the_unfinished_sentence():
    splitter = UtteranceSplitter(by_loudness)
    splitter.push(silent(1))
    assert splitter.running is None
    assert not splitter.speaking
    splitter.push(spoken(1.5))
    assert splitter.speaking
    assert splitter.running.start < 1
    assert splitter.running.end == pytest.approx(2.5, abs=FRAME_SECONDS)
    splitter.push(silent(1))
    assert splitter.running is None


def test_the_quietest_frame_prefers_a_real_pause():
    scores = np.ones(100, dtype=np.float32)
    levels = np.full(100, -20.0, dtype=np.float32)
    levels[60] = -35
    scores[80:86] = 0.1
    levels[80:86] = -45
    assert 80 <= quietest_frame(scores, levels, 30) <= 86
