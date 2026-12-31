from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from common import HOME
from legacy_corrector import TextCorrector

LAST_COMMIT_OF_VERSION_1 = "50bca35"
MODULES = ("smart_postprocessor", "quality_feedback", "german_vocabulary", "learning_corrector")


def fetch_modules() -> Path:
    folder = HOME / "legacy" / "app"
    folder.mkdir(parents=True, exist_ok=True)
    for name in MODULES:
        target = folder / f"{name}.py"
        if not target.exists():
            source = subprocess.run(
                ["git", "show", f"{LAST_COMMIT_OF_VERSION_1}:app/{name}.py"],
                cwd=Path(__file__).parent,
                check=True,
                capture_output=True,
            )
            target.write_bytes(source.stdout)
    return folder


@dataclass(frozen=True, slots=True)
class OldRules:
    on_piece: Callable[[str], str]
    on_note: Callable[[str], str]

    def __call__(self, text: str) -> str:
        return self.on_note(self.on_piece(text))

    def saved(self, pieces: Sequence[str]) -> str:
        return self.on_note(" ".join(filter(None, map(self.on_piece, pieces))))


def all_rules() -> OldRules:
    sys.path.insert(0, str(fetch_modules()))
    import smart_postprocessor
    from quality_feedback import apply_logic_correction

    corrector = TextCorrector("de")

    def on_piece(text: str) -> str:
        if not text.strip():
            return ""
        text = smart_postprocessor.process_realtime(corrector.correct_instant(text), "", "de")
        return apply_logic_correction(text.strip(), "de")[0]

    def on_note(text: str) -> str:
        return smart_postprocessor.process_final(corrector.correct_full(text), None, "de")

    return OldRules(on_piece, on_note)
