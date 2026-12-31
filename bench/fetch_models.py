from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from common import MODELS
from huggingface_hub import hf_hub_download

SPEAKER_MODELS = "csukuangfj/speaker-embedding-models"
REDIMNET_B3 = "diarizeapp/redimnet2-b3-onnx"
WHISPER_FILES = ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")
PARAKEET_FILES = (
    "config.json",
    "vocab.txt",
    "encoder-model.onnx",
    "encoder-model.onnx.data",
    "decoder_joint-model.onnx",
    "encoder-model.int8.onnx",
    "decoder_joint-model.int8.onnx",
)
ECAPA_FILES = (
    "hyperparams.yaml",
    "embedding_model.ckpt",
    "mean_var_norm_emb.ckpt",
    "classifier.ckpt",
    "label_encoder.txt",
)

FILES: dict[str, list[tuple[str, str, str]]] = {
    "whisper-small": [("Systran/faster-whisper-small", name, name) for name in WHISPER_FILES],
    "whisper-medium": [("Systran/faster-whisper-medium", name, name) for name in WHISPER_FILES],
    "whisper-turbo": [
        ("deepdml/faster-whisper-large-v3-turbo-ct2", name, name)
        for name in (
            "config.json",
            "preprocessor_config.json",
            "model.bin",
            "tokenizer.json",
            "vocabulary.json",
        )
    ],
    "parakeet": [("istupakov/parakeet-tdt-0.6b-v3-onnx", name, name) for name in PARAKEET_FILES],
    "ecapa": [("speechbrain/spkrec-ecapa-voxceleb", name, name) for name in ECAPA_FILES],
    "encoders": [
        (SPEAKER_MODELS, "wespeaker_en_voxceleb_resnet34_LM.onnx", "wespeaker_resnet34_lm.onnx"),
        (SPEAKER_MODELS, "3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx", "campplus_en.onnx"),
        (
            SPEAKER_MODELS,
            "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx",
            "campplus_zh_en.onnx",
        ),
        (SPEAKER_MODELS, "3dspeaker_speech_eres2netv2_sv_zh-cn_16k-common.onnx", "eres2netv2.onnx"),
        ("soniqo/ReDimNet2-B6-ONNX-FP32", "ReDimNet2B6.onnx", "redimnet2_b6.onnx"),
        (REDIMNET_B3, "redimnet2_b3_lm.fp16.onnx", "redimnet2_b3_lm.fp16.onnx"),
        (REDIMNET_B3, "redimnet2_b3_lm.int8.onnx", "redimnet2_b3_lm.int8.onnx"),
    ],
}


def fetch(folder: str) -> None:
    for repo, source, name in FILES[folder]:
        target = MODELS / folder / name
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(hf_hub_download(repo, source)), target)
        print(target, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("folders", nargs="*", default=list(FILES))
    for folder in parser.parse_args().folders:
        fetch(folder)


if __name__ == "__main__":
    main()
