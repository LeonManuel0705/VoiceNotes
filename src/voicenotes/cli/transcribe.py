from __future__ import annotations

import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from ..config import Paths
from ..errors import NoAudio, NoSpeech, VoiceNotesError
from ..services import Backend
from ..services.exports import free_name
from ..services.listening import listening_options
from ..services.titles import file_title
from ..store import Library, LibraryError
from ..store.database import timestamp
from ..types import Analysis, KnownVoice
from .terminal import CommandError, ProgressLine, command_name, note

BINARY_FORMATS = ("docx", "pdf")
STEPS = {"decode": "reading", "listen": "listening", "speakers": "telling voices apart", "write": "writing"}


def transcribe(
    files: Sequence[Path],
    *,
    export_format: str | None,
    output: Path | None,
    language: str | None,
    only: str | None,
    backend: Backend | None = None,
) -> int:
    from ..export import render

    if output is not None and len(files) > 1:
        refuse_file(output)
    paths = Paths.resolve().ensure()
    into_folder = output is not None and (len(files) > 1 or output.is_dir() or not output.suffix)
    export_format = export_format or suffix_format(output, into_folder) or "txt"
    if output is None and export_format in BINARY_FORMATS:
        raise CommandError(
            f"A {export_format} file cannot be printed here. Say where to save it with --output."
        )
    backend = backend or local_backend(paths)
    try:
        backend.require_speech()
    except LibraryError as error:
        raise CommandError(f"{error} Run: {command_name()} models download") from error
    library = Library(paths.database)
    try:
        listening = listening_options(library, backend)
        voices = listening["voices"]
        wanted = find_voice(voices, only) if only else None
    finally:
        library.close()
    if into_folder and output is not None:
        output.mkdir(parents=True, exist_ok=True)
    failed = 0
    written: set[str] = set()
    for file in files:
        line = ProgressLine(file.name)
        try:
            if not file.is_file():
                raise NoAudio("there is no such file")
            line.update(STEPS["decode"], 0.0)
            analysis = backend.analyse(
                backend.load_audio(file),
                note={"source": "file", "segments": []},
                language=language,
                **listening,
                progress=lambda stage, done, line=line: line.update(STEPS.get(stage, stage), done),
            )
            shape = as_note(file_title(file.name), analysis, voices)
            if wanted is not None:
                keep_only(shape, wanted)
            data, _, _ = render(shape, export_format)
        except (VoiceNotesError, OSError) as error:
            line.clear()
            note(f"voicenotes: {file}: {error}")
            failed += 1
            continue
        line.clear()
        if output is None:
            sys.stdout.write(data.decode().rstrip("\n") + "\n")
            sys.stdout.flush()
            continue
        target = output / free_name(f"{file.stem}.{export_format}", written) if into_folder else output
        target.write_bytes(data)
        note(f"{file.name} -> {target}")
    backend.release()
    return 1 if failed else 0


def local_backend(paths: Paths) -> Backend:
    from ..services.local import LocalBackend

    return LocalBackend(paths.models)


def refuse_file(output: Path) -> None:
    from ..export import FORMATS

    if output.is_file() or (output.suffix.lower().lstrip(".") in FORMATS and not output.is_dir()):
        raise CommandError(
            f"For several files --output is a folder, but {output.name} looks like a file. "
            "Name a folder and choose the format with --format."
        )


def suffix_format(output: Path | None, into_folder: bool) -> str | None:
    if output is None or into_folder:
        return None
    from ..export import FORMATS

    ending = output.suffix.lower().lstrip(".")
    if ending not in FORMATS:
        raise CommandError(f"The ending .{ending} is not a known format. Choose one with --format.")
    return ending


def find_voice(voices: Sequence[KnownVoice], name: str) -> KnownVoice:
    for voice in voices:
        if voice.name.casefold() == name.strip().casefold():
            return voice
    known = ", ".join(voice.name for voice in voices) or "none yet"
    raise CommandError(f"There is no saved voice called {name}. Saved voices: {known}.")


def as_note(title: str, analysis: Analysis, voices: Sequence[KnownVoice]) -> dict:
    names = {voice.id: voice.name for voice in voices}
    created = timestamp(datetime.now(UTC))
    ids = {speaker.index: place for place, speaker in enumerate(analysis.speakers, start=1)}
    return {
        "id": 0,
        "title": title,
        "folder_id": None,
        "status": "ready",
        "source": "file",
        "language": analysis.language,
        "engine": analysis.engine,
        "duration": round(analysis.duration, 3),
        "has_audio": False,
        "error": None,
        "created_at": created,
        "updated_at": created,
        "tags": [],
        "preview": "",
        "signature": [],
        "insights": None,
        "speakers": [
            {
                "id": ids[speaker.index],
                "position": ids[speaker.index],
                "label": names.get(speaker.voice_id),
                "voice_id": speaker.voice_id,
                "color": (ids[speaker.index] - 1) % 8,
                "hidden": False,
                "seconds": round(
                    sum(part.end - part.start for part in analysis.segments if part.speaker == speaker.index),
                    2,
                ),
            }
            for speaker in analysis.speakers
        ],
        "segments": [
            {
                "id": place,
                "start": round(segment.start, 3),
                "end": round(segment.end, 3),
                "speaker_id": ids.get(segment.speaker) if segment.speaker is not None else None,
                "text": segment.text,
                "original": segment.text,
                "edited": False,
                "confidence": round(segment.confidence, 3),
                "words": [[round(word.start, 3), round(word.end, 3), word.text] for word in segment.words],
            }
            for place, segment in enumerate(analysis.segments, start=1)
        ],
    }


def keep_only(shape: dict, voice: KnownVoice) -> None:
    kept = {speaker["id"] for speaker in shape["speakers"] if speaker["voice_id"] == voice.id}
    if not kept:
        raise NoSpeech(f"{voice.name} does not speak in this file")
    shape["speakers"] = [speaker for speaker in shape["speakers"] if speaker["id"] in kept]
    shape["segments"] = [segment for segment in shape["segments"] if segment["speaker_id"] in kept]
