from __future__ import annotations

import argparse
import json
import math
import time
import zlib
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache

import numpy as np
from acoustics import at_snr, babble
from common import MODELS, OUTPUT, SAMPLE_RATE, THREADS, Clip, load_audio, load_clips, seed_of, store_result
from legacy import LiveWhisper, file_transcription, load_whisper, recorder_chunks
from normalise import words
from scoring import Edits, compare, word_error_rate

DATASETS = ("mls_test", "fleurs_test")
CONDITIONS = {"clean": None, "20 dB": 20.0, "10 dB": 10.0, "0 dB": 0.0}
CLEAN_PER_SPEAKER = 5
CLEAN_SENTENCES = 100
NOISY_PER_SPEAKER = 3
NOISY_SENTENCES = 60
PAIRS = {
    "new_live": "old_live",
    "old_live_uncut": "old_live",
    "new_file": "old_file",
    "new_file_int8": "old_file",
    "turbo": "old_file",
    "new_app": "old_file",
}


@dataclass(frozen=True, slots=True)
class Heard:
    pieces: tuple[str, ...]
    lost_at_stop: str = ""
    main_voice: str | None = None


Hear = Callable[[np.ndarray], Heard]


@cache
def selection(dataset: str, condition: str) -> tuple[Clip, ...]:
    groups = defaultdict(list)
    for clip in load_clips(dataset):
        groups[clip.speaker or clip.chapter].append(clip)
    clean = condition == "clean"
    if dataset == "fleurs_test":
        sentences = [clips[0] for _, clips in sorted(groups.items(), key=lambda item: int(item[0]))]
        return tuple(sentences[: CLEAN_SENTENCES if clean else NOISY_SENTENCES])
    count = CLEAN_PER_SPEAKER if clean else NOISY_PER_SPEAKER
    return tuple(clips[rank] for rank in range(count) for clips in groups.values() if rank < len(clips))


def audio_for(clip: Clip, condition: str) -> np.ndarray:
    audio = load_audio(clip)
    snr = CONDITIONS[condition]
    if snr is None:
        return audio
    return at_snr(
        audio, babble(len(audio), np.random.default_rng(seed_of(clip.id, "babble")), "mls_dev"), snr
    )


def old_live(gpu: bool) -> Hear:
    live = LiveWhisper(load_whisper("small", gpu))

    def hear(audio: np.ndarray) -> Heard:
        live.reset()
        saved, lost = [], ""
        for chunk in recorder_chunks(audio):
            text = live.hear(chunk.audio)
            if chunk.lost_at_stop:
                lost = text
            else:
                saved.append(text)
        return Heard(tuple(saved), lost)

    return hear


def old_live_uncut(gpu: bool) -> Hear:
    live = LiveWhisper(load_whisper("small", gpu))

    def hear(audio: np.ndarray) -> Heard:
        live.reset()
        return Heard((live.hear(audio),))

    return hear


def whisper_file(name: str) -> Callable[[bool], Hear]:
    def load(gpu: bool) -> Hear:
        model = load_whisper(name, gpu)
        return lambda audio: Heard((file_transcription(model, audio),))

    return load


@cache
def parakeet_words(quantization: str | None, gpu: bool) -> Callable[[np.ndarray], tuple]:
    import onnx_asr
    import onnxruntime

    from voicenotes.speech.words import Token, merge_tokens

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = THREADS
    options.log_severity_level = 3
    model = onnx_asr.load_model(
        "nemo-parakeet-tdt-0.6b-v3",
        MODELS / "parakeet",
        quantization=quantization,
        sess_options=options,
        providers=["CUDAExecutionProvider", "CPUExecutionProvider"] if gpu else ["CPUExecutionProvider"],
    ).with_timestamps()
    heard: dict[int, tuple] = {}

    def listen(samples: np.ndarray) -> tuple:
        key = zlib.crc32(samples.tobytes())
        if key not in heard:
            result = model.recognize(samples, sample_rate=SAMPLE_RATE)
            parts = zip(result.tokens, result.timestamps, result.end_timestamps, result.logprobs, strict=True)
            heard[key] = merge_tokens(
                Token(text, start, end, math.exp(score)) for text, start, end, score in parts
            )
        return heard[key]

    return listen


def new_file(quantization: str | None, language: str | None) -> Callable[[bool], Hear]:
    def load(gpu: bool) -> Hear:
        from voicenotes.speech.chunks import transcribe_chunks

        listen = parakeet_words(quantization, gpu)

        def hear(audio: np.ndarray) -> Heard:
            transcript = transcribe_chunks(audio, listen, engine="parakeet", language=language, progress=None)
            return Heard((transcript.text,))

        return hear

    return load


def new_live(language: str | None) -> Callable[[bool], Hear]:
    def load(gpu: bool) -> Hear:
        from voicenotes.audio.vad import UtteranceSplitter
        from voicenotes.live import REMEMBERED_WORDS
        from voicenotes.speech.chunks import listen_alone, transcribe_chunks
        from voicenotes.speech.invented import surely_spoken_language, without_invented

        def transcribe(audio: np.ndarray, spoken: str | None = None) -> tuple:
            listen = parakeet_words(None, gpu)
            return transcribe_chunks(audio, listen, engine="parakeet", language=spoken, progress=None).words

        def write_down(audio: np.ndarray, last_words: deque) -> str:
            def alone(start: float, end: float) -> tuple:
                return listen_alone(audio, start, end, transcribe)

            usual = language or surely_spoken_language(last_words)
            kept = without_invented(transcribe(audio, language), alone, usual)
            last_words.extend(kept)
            return " ".join(word.text for word in kept)

        def hear(audio: np.ndarray) -> Heard:
            splitter = UtteranceSplitter()
            utterances = []
            for start in range(0, len(audio), SAMPLE_RATE // 10):
                utterances += splitter.push(audio[start : start + SAMPLE_RATE // 10])
            utterances += splitter.flush()
            last_words: deque = deque(maxlen=REMEMBERED_WORDS)
            return Heard(tuple(write_down(utterance.audio, last_words) for utterance in utterances))

        return hear

    return load


@cache
def app_parts() -> tuple:
    from classroom import EmbeddedOnce

    from voicenotes.config import Paths
    from voicenotes.models import ModelStore
    from voicenotes.speakers.encoder import create_encoder
    from voicenotes.speech.registry import create_engine

    store = ModelStore(Paths.resolve().models)
    return create_engine(store), EmbeddedOnce(create_encoder(store))


def new_app(language: str | None) -> Callable[[bool], Hear]:
    def load(gpu: bool) -> Hear:
        from voicenotes.errors import NoSpeech
        from voicenotes.pipeline import analyse

        engine, encoder = app_parts()

        def hear(audio: np.ndarray) -> Heard:
            try:
                analysis = analyse(audio, engine=engine, encoder=encoder, language=language)
            except NoSpeech:
                return Heard((), main_voice="")
            main = max(analysis.speakers, key=lambda speaker: speaker.seconds).index
            return Heard(
                tuple(segment.text for segment in analysis.segments),
                main_voice=" ".join(segment.text for segment in analysis.segments if segment.speaker == main),
            )

        return hear

    return load


RECOGNISERS: dict[str, tuple[str, Callable[[bool], Hear]]] = {
    "old_live": ("VoiceNotes 1 live: Whisper small in 3 s pieces", old_live),
    "new_live": ("VoiceNotes 2 live: Parakeet on whole utterances", new_live(None)),
    "old_file": ("VoiceNotes 1 files: Whisper medium", whisper_file("medium")),
    "new_file": ("VoiceNotes 2 files: Parakeet, full precision", new_file(None, None)),
    "new_file_int8": ("VoiceNotes 2 files: Parakeet int8", new_file("int8", None)),
    "new_app": ("VoiceNotes 2, whole program", new_app(None)),
    "new_live_german": ("VoiceNotes 2 live, language set to German", new_live("de")),
    "new_file_german": ("VoiceNotes 2 files, language set to German", new_file(None, "de")),
    "new_app_german": ("VoiceNotes 2, whole program, language set to German", new_app("de")),
    "turbo": ("Whisper large-v3-turbo", whisper_file("turbo")),
    "old_live_uncut": ("Whisper small, live settings, clip not cut", old_live_uncut),
}


def transcripts(name: str, dataset: str, condition: str) -> dict[str, dict]:
    path = OUTPUT / "speech" / f"{name}-{dataset}-{condition.replace(' ', '')}.jsonl"
    if not path.exists():
        return {}
    return {
        entry["id"]: entry
        for line in path.read_text(encoding="utf-8").splitlines()
        if (entry := json.loads(line))
    }


def transcribe(name: str, dataset: str, condition: str, load: Callable[[], Hear]) -> None:
    done = transcripts(name, dataset, condition)
    missing = [clip for clip in selection(dataset, condition) if clip.id not in done]
    if not missing:
        return
    hear = load()
    path = OUTPUT / "speech" / f"{name}-{dataset}-{condition.replace(' ', '')}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    began = time.perf_counter()
    with path.open("a", encoding="utf-8") as output:
        for clip in missing:
            audio = audio_for(clip, condition)
            started = time.perf_counter()
            heard = hear(audio)
            entry: dict = {
                "id": clip.id,
                "text": " ".join(filter(None, [*heard.pieces, heard.lost_at_stop])),
                "pieces": heard.pieces,
                "lost_at_stop": heard.lost_at_stop,
                "seconds": round(time.perf_counter() - started, 3),
            }
            if heard.main_voice is not None:
                entry["main_voice"] = heard.main_voice
            output.write(json.dumps(entry, ensure_ascii=False) + "\n")
            output.flush()
    print(
        f"{name} {dataset} {condition}: {len(missing)} clips in {time.perf_counter() - began:.0f} s",
        flush=True,
    )


def scored(
    name: str,
    dataset: str,
    condition: str,
    *,
    modernise: bool = True,
    text_of: Callable[[dict], str] = lambda entry: entry["text"],
) -> tuple[list[Edits], list[str]] | None:
    heard = transcripts(name, dataset, condition)
    clips = selection(dataset, condition)
    if any(clip.id not in heard for clip in clips):
        return None
    edits = [
        compare(words(clip.text, modernise), words(text_of(heard[clip.id]), modernise)) for clip in clips
    ]
    return edits, [clip.speaker or clip.id for clip in clips]


def improvement(old: list[Edits], new: list[Edits], groups: list[str]) -> dict:
    names = sorted(set(groups))
    errors = np.zeros((2, len(names)))
    for index, group in enumerate(groups):
        errors[:, names.index(group)] += (old[index].errors, new[index].errors)
    draws = np.random.default_rng(13).integers(0, len(names), (2000, len(names)))
    ratios = errors[1][draws].sum(axis=1) / errors[0][draws].sum(axis=1)
    low, high = np.percentile(ratios, [2.5, 97.5])
    share = errors[1].sum() / errors[0].sum()
    return {"errors_left": round(100 * share, 1), "low": round(100 * low, 1), "high": round(100 * high, 1)}


def report() -> None:
    table: dict = {}
    for name, (label, _) in RECOGNISERS.items():
        rows: dict = {}
        for dataset in DATASETS:
            for condition in CONDITIONS:
                result = scored(name, dataset, condition)
                if result is None:
                    continue
                row = word_error_rate(*result)
                if condition == "clean":
                    strict = scored(name, dataset, condition, modernise=False)
                    row["wer_old_spelling_counted"] = word_error_rate(*strict)["wer"]
                if name == "old_live":
                    saved = scored(name, dataset, condition, text_of=lambda entry: " ".join(entry["pieces"]))
                    row["last_piece_lost_at_stop"] = word_error_rate(*saved)
                if name.startswith("new_app"):
                    kept = scored(name, dataset, condition, text_of=lambda entry: entry["main_voice"])
                    row["main_voice_kept"] = word_error_rate(*kept)
                if (old := PAIRS.get(name)) and (before := scored(old, dataset, condition)):
                    row[f"against_{old}"] = improvement(before[0], result[0], result[1])
                rows[f"{dataset} {condition}"] = row
                print(f"{name:16} {dataset:12} {condition:6} {row['wer']:6} [{row['low']}, {row['high']}]")
        if rows:
            table[name] = {"label": label, "results": rows}
    store_result("speech_recognition", table)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("recognisers", nargs="*", default=[])
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--conditions", nargs="*", default=list(CONDITIONS))
    parser.add_argument("--report", action="store_true")
    arguments = parser.parse_args()
    for name in arguments.recognisers:
        load = cache(lambda name=name: RECOGNISERS[name][1](arguments.gpu))
        for condition in arguments.conditions:
            for dataset in DATASETS:
                transcribe(name, dataset, condition, load)
    if arguments.report:
        report()


if __name__ == "__main__":
    main()
