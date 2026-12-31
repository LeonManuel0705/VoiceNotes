from __future__ import annotations

import argparse

from common import OUTPUT, load_audio, remember, store_result
from normalise import words
from scoring import compare, word_error_rate
from speech_recognition import RECOGNISERS, selection, transcripts

DATASET = "mls_test"
CLIPS = 15
NAMES = ("old_live", "old_file")


def on_processor(name: str) -> dict[str, str]:
    hear = RECOGNISERS[name][1](False)
    result = {}
    for clip in selection(DATASET, "clean")[:CLIPS]:
        heard = hear(load_audio(clip))
        result[clip.id] = " ".join(filter(None, [*heard.pieces, heard.lost_at_stop]))
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*", default=NAMES)
    result = {}
    for name in parser.parse_args().names:
        path = OUTPUT / "speech" / f"processor-{name}.json"
        processor = remember(path, lambda name=name: on_processor(name))
        card = transcripts(name, DATASET, "clean")
        clips = [clip for clip in selection(DATASET, "clean") if clip.id in processor]
        groups = [clip.id for clip in clips]
        texts = {"processor": processor, "graphics_card": {key: entry["text"] for key, entry in card.items()}}
        result[name] = {
            place: word_error_rate(
                [compare(words(clip.text), words(heard[clip.id])) for clip in clips], groups
            )["wer"]
            for place, heard in texts.items()
        }
        result[name]["clips"] = len(clips)
        same = [words(processor[clip.id]) == words(card[clip.id]["text"]) for clip in clips]
        result[name]["identical_texts"] = sum(same)
        print(name, result[name], flush=True)
    store_result("processor_check", result)


if __name__ == "__main__":
    main()
