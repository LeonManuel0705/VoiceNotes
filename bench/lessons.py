from __future__ import annotations

import argparse
import math
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass
from functools import cache
from itertools import cycle

import numpy as np
from acoustics import babble, in_room, loudness, room_response, through_common_microphone, ventilation
from common import (
    MODELS,
    OUTPUT,
    SAMPLE_RATE,
    THREADS,
    Clip,
    load_audio,
    load_clips,
    read_json,
    seed_of,
    write_json,
)
from scoring import alignment

CASTS = {"a": "mls_test", "b": "mls_train"}
LESSONS_PER_CAST = 6
MINUTES = 6.0
LONG_LESSONS = {"long60": 60.0, "long90": 90.0, "unseen60": 60.0}
LONG_CASTS = {"long60": "mls_long", "long90": "mls_long", "unseen60": "mls_unseen"}
LONG_TEACHER_CLIPS = {"long60": 190, "long90": 280, "unseen60": 190}
LONG_STUDENT_CLIPS = 24
TEACHER_CLIPS = 30
STUDENT_CLIPS = 12
NOISE_LEVELS = {"quiet": 20.0, "busy": 10.0}
ENROLMENT_CLIPS = 4
ENROLMENT_SECONDS = 33.0
VOICE_LEVEL = 0.05
LONGEST_HUM = 600 * SAMPLE_RATE
SAVE_EVERY = 50
REVERBERATION = (0.45, 0.7)
FOLDER = OUTPUT / "lessons"
TIMES = OUTPUT / "word_times.json"


@dataclass(frozen=True, slots=True)
class SpokenWord:
    start: float
    end: float
    speaker: str
    text: str

    @property
    def middle(self) -> float:
        return (self.start + self.end) / 2


@dataclass(frozen=True, slots=True)
class Lesson:
    id: str
    teacher: str
    words: tuple[SpokenWord, ...]
    audio: np.ndarray
    enrolment: np.ndarray

    @property
    def seconds(self) -> float:
        return len(self.audio) / SAMPLE_RATE


@dataclass(frozen=True, slots=True)
class Excerpt:
    audio: np.ndarray
    words: list[tuple[float, float, str]]


def heard_words(tokens: list[str], times: list[float], duration: float) -> list[tuple[float, float, str]]:
    found: list[list] = []
    for index, (token, start) in enumerate(zip(tokens, times, strict=True)):
        following = times[index + 1] if index + 1 < len(times) else duration
        end = min(following, start + 0.32)
        if token.startswith((" ", "▁")) or not found:
            found.append([start, end, token.strip(" ▁")])
        else:
            found[-1][1:] = [end, found[-1][2] + token]
    return [(start, end, text) for start, end, text in found]


def timed_reference(clip: Clip, heard: list[tuple[float, float, str]]) -> list[tuple[float, float, str]]:
    reference = clip.text.split()
    plain = [word.lower().strip(".,!?;:»«„“\"'-") for _, _, word in heard]
    known: dict[int, tuple[float, float]] = {}
    for left, right in alignment(reference, plain):
        if left is not None and right is not None:
            known[left] = heard[right][:2]
    anchors = sorted(known)
    starts = np.interp(range(len(reference)), anchors, [known[index][0] for index in anchors])
    ends = np.interp(range(len(reference)), anchors, [known[index][1] for index in anchors])
    return [
        (float(start), float(end), word) for start, end, word in zip(starts, ends, reference, strict=True)
    ]


@cache
def speakers(dataset: str) -> dict[str, list[Clip]]:
    groups = defaultdict(list)
    for clip in load_clips(dataset):
        groups[clip.speaker].append(clip)
    return {name: clips for name, clips in sorted(groups.items()) if len(clips) >= STUDENT_CLIPS}


@dataclass(frozen=True, slots=True)
class Plan:
    dataset: str
    teacher: str
    minutes: float = MINUTES
    students: tuple[int, int] = (4, 7)
    teacher_clips: int = TEACHER_CLIPS
    student_clips: int = STUDENT_CLIPS


def plan(name: str) -> Plan:
    if name in LONG_LESSONS:
        cast = LONG_CASTS[name]
        sharing = [lesson for lesson, other in LONG_CASTS.items() if other == cast]
        clips_needed = max(LONG_TEACHER_CLIPS[lesson] for lesson in sharing)
        return Plan(
            cast,
            teachers(cast, clips_needed)[sharing.index(name)],
            LONG_LESSONS[name],
            (12, 13),
            LONG_TEACHER_CLIPS[name],
            LONG_STUDENT_CLIPS,
        )
    dataset = CASTS[name[0]]
    return Plan(dataset, teachers(dataset)[int(name[1:])])


@cache
def teachers(dataset: str, clips_needed: int = TEACHER_CLIPS) -> list[str]:
    able = [name for name, clips in speakers(dataset).items() if len(clips) >= clips_needed]
    return [str(name) for name in np.random.default_rng(2026).permutation(able)[:LESSONS_PER_CAST]]


def lesson_names() -> list[str]:
    return [f"{group}{number}" for group in CASTS for number in range(LESSONS_PER_CAST)]


def used_clips(names: Sequence[str]) -> list[Clip]:
    used: dict[str, Clip] = {}
    for chosen in map(plan, names):
        for name, clips in speakers(chosen.dataset).items():
            count = chosen.teacher_clips if name == chosen.teacher else chosen.student_clips
            used.update((clip.id, clip) for clip in clips[:count])
    return list(used.values())


def measure_word_times(clips: Sequence[Clip], gpu: bool) -> None:
    import onnx_asr
    import onnxruntime

    providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if gpu else ["CPUExecutionProvider"]
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = THREADS
    options.log_severity_level = 3
    model = onnx_asr.load_model(
        "nemo-parakeet-tdt-0.6b-v3", MODELS / "parakeet", sess_options=options, providers=providers
    ).with_timestamps()
    result = read_json(TIMES) if TIMES.exists() else {}
    for clip in clips:
        if clip.id in result:
            continue
        heard = model.recognize(load_audio(clip), sample_rate=SAMPLE_RATE)
        result[clip.id] = timed_reference(clip, heard_words(heard.tokens, heard.timestamps, clip.seconds))
        if len(result) % SAVE_EVERY == 0:
            write_json(TIMES, result)
    write_json(TIMES, result)


def excerpt(clip: Clip, times: dict, seconds: float | None, rng: np.random.Generator) -> Excerpt:
    audio = through_common_microphone(load_audio(clip), clip.dataset, clip.speaker)
    audio = audio / loudness(audio) * VOICE_LEVEL
    words = [tuple(entry) for entry in times[clip.id]]
    if seconds is not None:
        starts = [index for index, word in enumerate(words) if word[0] + seconds < words[-1][1]] or [0]
        first = int(rng.choice(starts))
        last = max(
            index
            for index in range(first, len(words))
            if index == first or words[index][1] - words[first][0] <= seconds
        )
        words = words[first : last + 1]
    begin, end = max(0.0, words[0][0] - 0.1), min(clip.seconds, words[-1][1] + 0.15)
    piece = audio[int(begin * SAMPLE_RATE) : int(end * SAMPLE_RATE)].copy()
    fade = np.linspace(0, 1, SAMPLE_RATE // 50, dtype=np.float32)
    piece[: len(fade)] *= fade
    piece[-len(fade) :] *= fade[::-1]
    return Excerpt(piece, [(start - begin, stop - begin, text) for start, stop, text in words])


def script(
    teacher: Sequence[Clip], students: Sequence[Iterable[Clip]], rng: np.random.Generator
) -> Iterator[tuple[Clip, float | None, float]]:
    own = iter(teacher)
    others = [iter(clips) for clips in students]
    while True:
        for _ in range(rng.integers(1, 3)):
            clip = next(own, None)
            if clip is None:
                return
            yield clip, None, rng.uniform(0.3, 1.2)
        for _ in range(rng.integers(1, 5)):
            clip = next(others[rng.integers(len(others))], None)
            if clip is not None:
                overlaps = rng.random() < 0.3
                yield (
                    clip,
                    rng.uniform(1.2, 5.0),
                    -rng.uniform(0.3, 1.2) if overlaps else rng.uniform(0.15, 0.9),
                )


def build(name: str, noise: str) -> Lesson:
    times = read_json(TIMES)
    chosen = plan(name)
    groups = speakers(chosen.dataset)
    rng = np.random.default_rng(seed_of("lesson", name))
    teacher = chosen.teacher
    others = [speaker for speaker in groups if speaker != teacher]
    students = [str(speaker) for speaker in rng.choice(others, rng.integers(*chosen.students), replace=False)]
    reverberation = rng.uniform(*REVERBERATION)
    responses = {teacher: room_response(rng.uniform(2.0, 4.0), reverberation, rng)}
    gains = {teacher: 1.0}
    for student in students:
        responses[student] = room_response(rng.uniform(1.0, 6.0), reverberation, rng)
        gains[student] = 10 ** (rng.uniform(-8.0, 2.0) / 20)

    is_long = name in LONG_LESSONS
    length = int(chosen.minutes * 60 * SAMPLE_RATE)
    track = np.zeros(length + 120 * SAMPLE_RATE, dtype=np.float32)
    spoken: list[SpokenWord] = []
    position = 0.5
    lines = groups[teacher][ENROLMENT_CLIPS : chosen.teacher_clips]
    interjections = [groups[student][: chosen.student_clips] for student in students]
    if is_long:
        interjections = [cycle(clips) for clips in interjections]
    for clip, seconds, gap in script(lines, interjections, rng):
        if position >= chosen.minutes * 60:
            break
        piece = excerpt(clip, times, seconds, rng)
        start = max(0.0, position + gap)
        offset = int(start * SAMPLE_RATE)
        wet = (
            in_room(np.pad(piece.audio, (0, SAMPLE_RATE // 2)), responses[clip.speaker]) * gains[clip.speaker]
        )
        track[offset : offset + len(wet)] += wet[: len(track) - offset]
        spoken += [
            SpokenWord(start + left, start + right, clip.speaker, text) for left, right, text in piece.words
        ]
        position = start + len(piece.audio) / SAMPLE_RATE
    end = math.ceil((position + 1.0) / 60) * 60 if is_long else position + 1.0
    track = track[: int(end * SAMPLE_RATE)]

    def add_noise(audio: np.ndarray) -> np.ndarray:
        murmur = babble(len(audio), rng, "mls_dev")
        hum = np.resize(ventilation(min(len(audio), LONGEST_HUM), rng), len(audio))
        noise_track = hum / loudness(hum) + 0.7 * murmur / loudness(murmur)
        level = VOICE_LEVEL / 10 ** (NOISE_LEVELS[noise] / 20)
        return np.clip(audio + noise_track / loudness(noise_track) * level, -1, 1).astype(np.float32)

    introduction = np.concatenate(
        [excerpt(clip, times, None, rng).audio for clip in groups[teacher][:ENROLMENT_CLIPS]]
    )
    introduction = in_room(introduction[: int(ENROLMENT_SECONDS * SAMPLE_RATE)], responses[teacher])
    spoken.sort(key=lambda word: word.start)
    return Lesson(f"{name}-{noise}", teacher, tuple(spoken), add_noise(track), add_noise(introduction))


def to_16_bit(audio: np.ndarray) -> np.ndarray:
    return np.round(audio * 32767).astype(np.int16)


def to_float(audio: np.ndarray) -> np.ndarray:
    return audio if audio.dtype == np.float32 else audio.astype(np.float32) / 32767


def load(name: str, noise: str) -> Lesson:
    path = FOLDER / f"{name}-{noise}.npz"
    if not path.exists():
        lesson = build(name, noise)
        FOLDER.mkdir(parents=True, exist_ok=True)
        store = to_16_bit if name in LONG_LESSONS else np.asarray
        np.savez(path, audio=store(lesson.audio), enrolment=store(lesson.enrolment))
        write_json(
            path.with_suffix(".json"),
            {"teacher": lesson.teacher, "words": [asdict(word) for word in lesson.words]},
        )
    stored, truth = np.load(path), read_json(path.with_suffix(".json"))
    words = tuple(SpokenWord(**word) for word in truth["words"])
    return Lesson(
        f"{name}-{noise}", truth["teacher"], words, to_float(stored["audio"]), to_float(stored["enrolment"])
    )


def describe(lesson: Lesson) -> str:
    seconds = defaultdict(float)
    for word in lesson.words:
        seconds[word.speaker] += word.end - word.start
    share = seconds[lesson.teacher] / sum(seconds.values())
    return (
        f"{lesson.id:8} {lesson.seconds / 60:.1f} min, teacher {lesson.teacher} {100 * share:.0f} %, "
        f"{len(seconds) - 1} students, {len(lesson.words)} words"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*", default=[*lesson_names(), *LONG_LESSONS])
    parser.add_argument("--gpu", action="store_true")
    arguments = parser.parse_args()
    known = read_json(TIMES) if TIMES.exists() else {}
    clips = used_clips(arguments.names)
    if any(clip.id not in known for clip in clips):
        measure_word_times(clips, arguments.gpu)
    for name in arguments.names:
        for noise in NOISE_LEVELS:
            print(describe(load(name, noise)), flush=True)


if __name__ == "__main__":
    main()
