from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from ..config import Paths
from ..models import ModelDownloadError, ModelStore, catalogue
from ..services.titles import recording_title
from ..store import Library, LibraryError
from .terminal import CommandError, ProgressLine, interface_language

ROLES = {"speech": "speech to text", "voices": "telling voices apart", "insights": "summaries"}


def import_old_notes(source: Path) -> int:
    from ..store.legacy import import_legacy

    library = Library(Paths.resolve().ensure().database)
    language = interface_language()
    try:
        result = import_legacy(
            library,
            source.expanduser(),
            title_for=lambda moment, folder: recording_title(moment.astimezone(), language, folder),
        )
    except LibraryError as error:
        raise CommandError(str(error)) from error
    finally:
        library.close()
    print(f"Imported {result.notes} notes and {result.folders} folders.")
    if result.already_there:
        print(f"{result.already_there} notes were already here and stayed as they are.")
    return 0


def list_models() -> int:
    store = ModelStore(Paths.resolve().ensure().models)
    for spec in catalogue():
        state = "ready" if store.is_ready(spec) else "missing"
        need = "required" if spec.required else "optional"
        print(f"{spec.id:<24} {state:<8} {need:<9} {spec.size_mb:>5} MB  {spec.label}, {ROLES[spec.role]}")
    return 0


def download_models(ids: Sequence[str]) -> int:
    store = ModelStore(Paths.resolve().ensure().models)
    specs = {spec.id: spec for spec in catalogue()}
    unknown = [model_id for model_id in ids if model_id not in specs]
    if unknown:
        raise CommandError(f"Unknown model {', '.join(unknown)}. Available: {', '.join(specs)}.")
    for spec in [specs[model_id] for model_id in ids] or [spec for spec in specs.values() if spec.required]:
        if store.is_ready(spec):
            print(f"{spec.label} is already here.")
            continue
        line = ProgressLine(f"{spec.label}, {spec.size_mb} MB")
        try:
            store.download(spec, lambda progress, line=line: line.update("downloading", progress))
        except ModelDownloadError as error:
            raise CommandError(str(error)) from error
        finally:
            line.clear()
        print(f"{spec.label} is ready.")
    return 0
