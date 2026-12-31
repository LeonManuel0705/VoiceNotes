from __future__ import annotations


def divide_segments(note: dict) -> tuple[list[dict], list[dict]]:
    hidden = {speaker["id"] for speaker in note["speakers"] if speaker["hidden"]}
    if hidden:
        hidden.add(None)
    visible = [segment for segment in note["segments"] if segment["speaker_id"] not in hidden]
    silenced = [segment for segment in note["segments"] if segment["speaker_id"] in hidden]
    return visible, silenced
