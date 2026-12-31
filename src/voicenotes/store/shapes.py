from __future__ import annotations

import json
import sqlite3
from difflib import SequenceMatcher

import numpy as np

PREVIEW_LENGTH = 180


def speaker_json(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "position": row["position"],
        "label": row["label"],
        "voice_id": row["voice_id"],
        "color": row["color"],
        "hidden": bool(row["hidden"]),
        "seconds": round(row["seconds"], 2),
    }


def segment_json(row: sqlite3.Row) -> dict:
    words = json.loads(row["words"])
    return {
        "id": row["id"],
        "start": row["start"],
        "end": row["end"],
        "speaker_id": row["speaker_id"],
        "moved": row["speaker_id"] != row["recognised_id"],
        "text": row["text"],
        "original": row["original"],
        "edited": bool(row["edited"]),
        "confidence": row["confidence"],
        "words": retime(words, row["text"]) if row["edited"] else words,
    }


def summary_json(row: sqlite3.Row, tags: list[str], speakers: list[dict]) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "folder_id": row["folder_id"],
        "status": row["status"],
        "source": row["source"],
        "language": row["language"],
        "engine": row["engine"],
        "duration": row["duration"],
        "has_audio": row["audio_file"] is not None,
        "error": row["error"],
        "error_code": row["error_code"],
        "broke_off": row["broke_off"],
        "example": bool(row["example"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "tags": tags,
        "speakers": speakers,
        "preview": shorten(row["preview"] or "", PREVIEW_LENGTH),
        "signature": json.loads(row["signature"]) if row["status"] == "ready" else [],
    }


def voice_json(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "color": row["color"],
        "seconds": round(row["seconds"], 1),
        "created_at": row["created_at"],
    }


def shorten(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:") + " …"


def pack_embedding(embedding: np.ndarray) -> bytes:
    return np.asarray(embedding, dtype="<f4").tobytes()


def unpack_embedding(data: bytes) -> np.ndarray:
    return np.frombuffer(data, dtype="<f4").astype(np.float32)


def blend(first: np.ndarray, first_weight: float, second: np.ndarray, second_weight: float) -> np.ndarray:
    total = max(first_weight + second_weight, 1e-6)
    mixed = (first * first_weight + second * second_weight) / total
    return mixed / max(float(np.linalg.norm(mixed)), 1e-9)


def retime(words: list[list], text: str) -> list[list]:
    wanted = text.split()
    if not words or not wanted:
        return []
    timed: list[list] = []
    matcher = SequenceMatcher(a=[word[2] for word in words], b=wanted, autojunk=False)
    for kind, old_from, old_to, new_from, new_to in matcher.get_opcodes():
        if kind == "delete":
            continue
        if old_to - old_from == new_to - new_from:
            timed.extend(
                [old[0], old[1], new]
                for old, new in zip(words[old_from:old_to], wanted[new_from:new_to], strict=True)
            )
            continue
        if kind == "replace":
            start, end = words[old_from][0], words[old_to - 1][1]
        else:
            start = words[old_from - 1][1] if old_from else words[0][0]
            end = words[old_from][0] if old_from < len(words) else words[-1][1]
        timed.extend(spread(wanted[new_from:new_to], start, max(start, end)))
    return timed


def spread(texts: list[str], start: float, end: float) -> list[list]:
    total = sum(len(text) for text in texts)
    timed = []
    position = start
    for text in texts:
        length = (end - start) * len(text) / total
        timed.append([round(position, 3), round(position + length, 3), text])
        position += length
    return timed
