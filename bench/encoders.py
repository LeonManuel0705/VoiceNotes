from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from common import MODELS, SAMPLE_RATE, THREADS
from features import normalised_fbank

FOLDER = MODELS / "encoders"
WINDOW_SAMPLES = 6 * SAMPLE_RATE
BATCH = 16

Embed = Callable[[Sequence[np.ndarray]], np.ndarray]


def unit(vectors: np.ndarray) -> np.ndarray:
    return vectors / (np.linalg.norm(vectors, axis=-1, keepdims=True) + 1e-9)


def onnx_session(path: Path, gpu: bool):
    import onnxruntime

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = THREADS
    options.log_severity_level = 3
    providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if gpu else ["CPUExecutionProvider"]
    return onnxruntime.InferenceSession(str(path), options, providers=providers)


def filled(audio: np.ndarray, length: int = WINDOW_SAMPLES) -> np.ndarray:
    if len(audio) >= length:
        start = (len(audio) - length) // 2
        return audio[start : start + length]
    return np.tile(audio, -(-length // len(audio)))[:length]


def old_preprocessing(audio: np.ndarray) -> np.ndarray:
    audio = audio - np.mean(audio)
    audio = audio / (np.max(np.abs(audio)) or 1.0) * 0.9
    audio = np.append(audio[0], audio[1:] - 0.97 * audio[:-1])
    return (audio / (np.max(np.abs(audio)) or 1.0) * 0.95).astype(np.float32)


def in_batches(
    clips: Sequence[np.ndarray], run: Callable[[np.ndarray], np.ndarray], batch: int
) -> np.ndarray:
    size = batch if len({len(clip) for clip in clips}) == 1 else 1
    parts = [run(np.stack(clips[start : start + size])) for start in range(0, len(clips), size)]
    return unit(np.concatenate(parts).astype(np.float32))


def fbank_encoder(filename: str, window: str, scale: float) -> Callable[[bool], Embed]:
    def load(gpu: bool) -> Embed:
        session = onnx_session(FOLDER / filename, gpu)
        name = session.get_inputs()[0].name

        def embed(clips: Sequence[np.ndarray]) -> np.ndarray:
            def run(batch: np.ndarray) -> np.ndarray:
                features = np.stack([normalised_fbank(clip, window, scale) for clip in batch])
                return session.run(None, {name: features})[0]

            return in_batches(clips, run, BATCH)

        return embed

    return load


def waveform_encoder(filename: str, length: int | None) -> Callable[[bool], Embed]:
    def load(gpu: bool) -> Embed:
        session = onnx_session(FOLDER / filename, gpu)
        entry = session.get_inputs()[0]
        kind = np.float16 if "float16" in entry.type else np.float32

        def embed(clips: Sequence[np.ndarray]) -> np.ndarray:
            def run(batch: np.ndarray) -> np.ndarray:
                audio = np.stack([filled(clip, length) for clip in batch]) if length else batch
                return session.run(None, {entry.name: audio.astype(kind)})[0]

            return in_batches(clips, run, 1 if isinstance(entry.shape[0], int) else BATCH)

        return embed

    return load


def ecapa_encoder(preprocess: Callable[[np.ndarray], np.ndarray] | None) -> Callable[[bool], Embed]:
    def load(gpu: bool) -> Embed:
        import torch
        from speechbrain.inference.speaker import EncoderClassifier
        from speechbrain.utils.fetching import LocalStrategy

        torch.set_num_threads(THREADS)
        folder = MODELS / "ecapa"
        model = EncoderClassifier.from_hparams(
            source=str(folder),
            savedir=str(folder),
            overrides={"pretrained_path": folder.as_posix()},
            local_strategy=LocalStrategy.COPY,
            run_opts={"device": "cuda" if gpu else "cpu"},
        )

        def embed(clips: Sequence[np.ndarray]) -> np.ndarray:
            def run(batch: np.ndarray) -> np.ndarray:
                audio = np.stack([preprocess(clip) for clip in batch]) if preprocess else batch
                with torch.no_grad():
                    return model.encode_batch(torch.from_numpy(audio)).squeeze(1).cpu().numpy()

            return in_batches(clips, run, BATCH)

        return embed

    return load


@dataclass(frozen=True, slots=True)
class EncoderSpec:
    label: str
    files: tuple[str, ...]
    load: Callable[[bool], Embed]


ENCODERS = {
    "ecapa_old": EncoderSpec(
        "ECAPA as VoiceNotes 1 fed it", ("../ecapa/embedding_model.ckpt",), ecapa_encoder(old_preprocessing)
    ),
    "ecapa": EncoderSpec("ECAPA-TDNN, plain input", ("../ecapa/embedding_model.ckpt",), ecapa_encoder(None)),
    "resnet34": EncoderSpec(
        "WeSpeaker ResNet34-LM",
        ("wespeaker_resnet34_lm.onnx",),
        fbank_encoder("wespeaker_resnet34_lm.onnx", "hamming", 32768.0),
    ),
    "campplus_en": EncoderSpec(
        "3D-Speaker CAM++ English", ("campplus_en.onnx",), fbank_encoder("campplus_en.onnx", "povey", 1.0)
    ),
    "campplus_zh_en": EncoderSpec(
        "3D-Speaker CAM++ Chinese and English",
        ("campplus_zh_en.onnx",),
        fbank_encoder("campplus_zh_en.onnx", "povey", 1.0),
    ),
    "eres2netv2": EncoderSpec(
        "3D-Speaker ERes2NetV2", ("eres2netv2.onnx",), fbank_encoder("eres2netv2.onnx", "povey", 1.0)
    ),
    "redimnet_b6": EncoderSpec(
        "ReDimNet2 B6", ("redimnet2_b6.onnx",), waveform_encoder("redimnet2_b6.onnx", WINDOW_SAMPLES)
    ),
    "redimnet_b3": EncoderSpec(
        "ReDimNet2 B3 fp16",
        ("redimnet2_b3_lm.fp16.onnx",),
        waveform_encoder("redimnet2_b3_lm.fp16.onnx", None),
    ),
    "redimnet_b3_int8": EncoderSpec(
        "ReDimNet2 B3 int8",
        ("redimnet2_b3_lm.int8.onnx",),
        waveform_encoder("redimnet2_b3_lm.int8.onnx", None),
    ),
}


def megabytes(spec: EncoderSpec) -> float:
    return round(sum((FOLDER / name).stat().st_size for name in spec.files) / 1e6, 1)
