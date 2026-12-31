from __future__ import annotations

import itertools
import sys
import types

import numpy as np
import pytest

from voicenotes import models
from voicenotes.audio.vad import FRAME
from voicenotes.speech import registry
from voicenotes.speech.chunks import LONGEST_CHUNK, SHORTEST_INPUT, Recording, plan_chunks, transcribe_chunks
from voicenotes.speech.whisper import Whisper
from voicenotes.types import SAMPLE_RATE, Word


def by_loudness(samples: np.ndarray) -> np.ndarray:
    return np.minimum(np.abs(samples.reshape(-1, FRAME)).max(axis=1) * 5, 1.0)


def spoken(seconds: float) -> np.ndarray:
    return np.full(int(seconds * SAMPLE_RATE), 0.2, dtype=np.float32)


def silent(seconds: float) -> np.ndarray:
    return np.zeros(int(seconds * SAMPLE_RATE), dtype=np.float32)


def transcribe(audio, listen, progress=None, language=None):
    return transcribe_chunks(
        audio, listen, engine="fake", language=language, progress=progress, scorer=by_loudness
    )


def test_long_audio_is_cut_in_pauses_and_nothing_spoken_is_missing():
    audio = np.concatenate([np.concatenate([spoken(7.3), silent(0.5)]) for _ in range(30)])
    chunks = plan_chunks(Recording.examine(audio, by_loudness))
    assert len(chunks) > 4
    for chunk in chunks:
        assert (chunk.last - chunk.first) / SAMPLE_RATE <= LONGEST_CHUNK + 0.1
    for before, after in itertools.pairwise(chunks):
        assert before.last == after.first
        assert np.abs(audio[before.last - 800 : before.last + 800]).max() == 0
    assert chunks[0].first == 0
    assert audio[chunks[-1].last :].any() == np.False_


def test_only_long_silence_is_skipped():
    audio = np.concatenate([silent(30), spoken(3), silent(2), spoken(3), silent(60), spoken(3), silent(30)])
    chunks = plan_chunks(Recording.examine(audio, by_loudness))
    assert [round(chunk.first / SAMPLE_RATE) for chunk in chunks] == [29, 97]
    assert [round(chunk.last / SAMPLE_RATE) for chunk in chunks] == [39, 102]


def words_where_loud(samples: np.ndarray) -> tuple[Word, ...]:
    seconds = np.flatnonzero(np.abs(samples[:: SAMPLE_RATE // 10]) > 0.1) / 10
    return tuple(Word(float(second), float(second) + 0.1, f"w{second:.1f}") for second in seconds)


def test_speech_the_model_skipped_is_heard_again():
    audio = np.concatenate([spoken(3), silent(0.4), spoken(5), silent(0.4), spoken(3)])
    calls = []

    def forgetful(samples):
        calls.append(samples.size / SAMPLE_RATE)
        words = words_where_loud(samples)
        return tuple(word for word in words if not 3 < word.start < 8.5) if len(calls) == 1 else words

    starts = [word.start for word in transcribe(audio, forgetful).words]
    assert len(calls) == 2
    assert 5 < calls[1] < 6.5
    assert starts == sorted(starts)
    assert np.diff(starts).max() < 0.6
    assert len(starts) == len({round(start, 1) for start in starts})


def test_a_model_that_hears_nothing_is_asked_only_once_more():
    calls = []
    transcript = transcribe(spoken(10), lambda samples: calls.append(samples.size) or ())
    assert len(calls) == 2
    assert transcript.words == ()


def test_word_times_count_from_the_start_of_the_recording():
    audio = np.concatenate([silent(20), spoken(2), silent(20), spoken(2)])
    heard = []

    def listen(samples):
        heard.append(samples)
        start = float(np.flatnonzero(samples)[0]) / SAMPLE_RATE
        return (Word(start, start + 0.5, "da", 0.8),)

    seen = []
    transcript = transcribe(audio, listen, seen.append)
    assert [word.start for word in transcript.words] == pytest.approx([20.0, 42.0], abs=0.01)
    assert transcript.duration == 44
    assert seen == sorted(seen)
    assert seen[-1] == pytest.approx(1.0)


def test_a_tiny_clip_is_padded_for_the_model():
    lengths = []
    transcribe(spoken(0.2), lambda samples: lengths.append(samples.size) or ())
    assert lengths == [SHORTEST_INPUT]


def test_silence_never_reaches_the_model():
    transcript = transcribe(silent(10), lambda samples: pytest.fail("the model heard silence"))
    assert transcript.words == ()
    assert transcript.language is None


def test_the_language_asked_for_wins_over_the_detected_one():
    words = tuple(
        Word(i, i + 1, text) for i, text in enumerate(["the", "and", "is", "not", "the", "and", "is"])
    )
    assert transcribe(spoken(2), lambda _: words).language == "en"
    assert transcribe(spoken(2), lambda _: words, language="de").language == "de"


def fill(folder, spec):
    target = folder / spec.id
    target.mkdir(parents=True)
    for file in spec.files:
        with (target / file.name).open("wb") as handle:
            handle.truncate(file.size)


@pytest.mark.parametrize(
    ("apple", "spec", "name"),
    [(True, models.PARAKEET_MLX, "parakeet-v3-mlx"), (False, models.PARAKEET_ONNX, "parakeet-v3-onnx")],
)
def test_the_registry_picks_the_engine_for_this_computer(tmp_path, monkeypatch, apple, spec, name):
    monkeypatch.setattr(registry, "is_apple_silicon", lambda: apple)
    store = models.ModelStore(tmp_path)
    with pytest.raises(models.ModelMissing, match="not downloaded"):
        registry.create_engine(store)
    fill(tmp_path, spec)
    assert registry.create_engine(store).name == name


def test_an_unknown_engine_is_named(tmp_path):
    with pytest.raises(ValueError, match="Unknown speech engine siri"):
        registry.create_engine(models.ModelStore(tmp_path), "siri")


def test_whisper_words_and_progress(monkeypatch, tmp_path):
    spoken_word = types.SimpleNamespace(start=0.5, end=0.9, word=" Hallo", probability=0.7)

    class Model:
        def __init__(self, path, **options):
            self.path = path

        def transcribe(self, audio, **options):
            parts = [
                types.SimpleNamespace(end=1.0, words=[spoken_word]),
                types.SimpleNamespace(end=9.0, words=[]),
            ]
            return iter(parts), types.SimpleNamespace(language="de")

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Model))
    seen = []
    transcript = Whisper(tmp_path).transcribe(silent(2), progress=seen.append)
    assert transcript.words == (Word(0.5, 0.9, "Hallo", 0.7),)
    assert transcript.language == "de"
    assert seen == [0.5, 1.0]
