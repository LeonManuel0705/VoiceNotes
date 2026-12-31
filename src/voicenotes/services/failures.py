from __future__ import annotations

import errno
import logging
import sqlite3

from ..errors import VoiceNotesError
from ..insights import InsightsError

log = logging.getLogger(__name__)


def describe(error: Exception, what: str) -> tuple[str, str]:
    if isinstance(error, VoiceNotesError):
        return error.code, str(error)
    if isinstance(error, InsightsError):
        return "failed", str(error)
    if is_disk_full(error):
        return "disk_full", "The disk is full."
    log.error(what, exc_info=error)
    return "failed", f"{what}: {error or type(error).__name__}"


def is_disk_full(error: Exception) -> bool:
    if isinstance(error, sqlite3.Error):
        return getattr(error, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL
    return isinstance(error, OSError) and error.errno in (errno.ENOSPC, errno.EDQUOT)
