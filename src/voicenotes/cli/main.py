from __future__ import annotations

import argparse
import logging
import sys
import webbrowser
from collections.abc import Callable, Sequence
from pathlib import Path

from .. import __version__
from ..config import PORT
from .terminal import CommandError, command_name

FORMATS = ("txt", "md", "json", "srt", "vtt", "docx", "pdf")


def main(
    argv: Sequence[str] | None = None, *, open_browser: Callable[[str], object] = webbrowser.open
) -> int:
    options = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    try:
        return options.run(options, open_browser) if options.run is run_serve else options.run(options)
    except CommandError as error:
        print(f"voicenotes: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return 130


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=command_name(), description="Record, transcribe and read back, entirely on this computer."
    )
    parser.add_argument("--version", action="version", version=f"VoiceNotes {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    serve = commands.add_parser("serve", help="start VoiceNotes and open it in the browser")
    serve.add_argument("--port", type=port_number, default=PORT, help=f"port to listen on (default {PORT})")
    serve.add_argument("--no-browser", action="store_true", help="do not open the browser")
    serve.add_argument(
        "--demo", action="store_true", help="show an example library, without microphone or models"
    )
    serve.set_defaults(run=run_serve)

    transcribe = commands.add_parser("transcribe", help="turn audio or video files into text")
    transcribe.add_argument("files", nargs="+", type=Path, metavar="FILE")
    transcribe.add_argument("--format", choices=FORMATS, help="default is txt, or the ending of --output")
    transcribe.add_argument(
        "--output", type=Path, metavar="PATH", help="a file, or a folder for several files"
    )
    transcribe.add_argument(
        "--language", type=language_code, metavar="CODE", help="de, en, ... (default: detect)"
    )
    transcribe.add_argument("--only", metavar="NAME", help="keep only the words of this saved voice")
    transcribe.set_defaults(run=run_transcribe)

    legacy = commands.add_parser("import-legacy", help="take over the notes of the first version")
    legacy.add_argument("path", type=Path, metavar="PATH", help="the old notes.db or its folder")
    legacy.set_defaults(run=run_import_legacy)

    models = commands.add_parser("models", help="show or download the speech models")
    models.set_defaults(run=run_list_models)
    actions = models.add_subparsers(dest="action", metavar="ACTION")
    actions.add_parser("list", help="show all models and their state").set_defaults(run=run_list_models)
    download = actions.add_parser("download", help="download models, by default the required ones")
    download.add_argument("ids", nargs="*", metavar="ID")
    download.set_defaults(run=run_download_models)

    doctor = commands.add_parser("doctor", help="check whether this computer is ready")
    doctor.set_defaults(run=run_doctor)
    return parser


def port_number(value: str) -> int:
    if not value.isdecimal() or not 1 <= int(value) <= 65535:
        raise argparse.ArgumentTypeError(f"{value} is not a port, choose a number from 1 to 65535")
    return int(value)


def language_code(value: str) -> str:
    code = value.lower()
    if not (code.isascii() and code.isalpha() and len(code) in (2, 3)):
        raise argparse.ArgumentTypeError(f"{value} is not a language code such as de or en")
    return code


def run_serve(options: argparse.Namespace, open_browser: Callable[[str], object]) -> int:
    from .serve import serve

    return serve(
        port=options.port, demo=options.demo, open_browser=None if options.no_browser else open_browser
    )


def run_transcribe(options: argparse.Namespace) -> int:
    from .transcribe import transcribe

    return transcribe(
        options.files,
        export_format=options.format,
        output=options.output,
        language=options.language,
        only=options.only,
    )


def run_import_legacy(options: argparse.Namespace) -> int:
    from .maintenance import import_old_notes

    return import_old_notes(options.path)


def run_list_models(options: argparse.Namespace) -> int:
    from .maintenance import list_models

    return list_models()


def run_download_models(options: argparse.Namespace) -> int:
    from .maintenance import download_models

    return download_models(options.ids)


def run_doctor(options: argparse.Namespace) -> int:
    from .doctor import doctor

    return doctor()
