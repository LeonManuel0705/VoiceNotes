from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from ..errors import DiskFull
from .errors import LibraryError
from .schema import MIGRATIONS, SEARCH_TABLES

BUSY_TIMEOUT_MS = 10_000
IDLE_CONNECTIONS = 8
LEAST_SQLITE = (3, 45, 0)
PAGES_PER_STEP = 200
COPY_ENDING = ".version-{}.db"


def timestamp(moment: datetime | None = None) -> str:
    moment = (moment or datetime.now(UTC)).astimezone(UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


class Database:
    def __init__(self, path: Path | str) -> None:
        if sqlite3.sqlite_version_info < LEAST_SQLITE:
            raise LibraryError(
                f"VoiceNotes needs SQLite 3.45, this Python brings {sqlite3.sqlite_version}. "
                "Install a current Python from python.org.",
                "sqlite_too_old",
            )
        self.path = Path(path)
        self._idle: list[sqlite3.Connection] = []
        self._pool_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._closed = False
        self._migrate()

    def _open(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = NORMAL")
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA secure_delete = ON")
        return connection

    def _migrate(self) -> None:
        try:
            self._apply_migrations()
        except sqlite3.DatabaseError as error:
            code = getattr(error, "sqlite_errorcode", None)
            if code in (sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_CORRUPT):
                raise LibraryError(
                    f"The library {self.path} is damaged and cannot be opened.", "library_damaged"
                ) from error
            if code == sqlite3.SQLITE_FULL:
                raise DiskFull("The disk is full, so the library cannot be opened.") from error
            raise

    def _apply_migrations(self) -> None:
        with closing(self._open()) as connection:
            version = self._version(connection)
            if version == len(MIGRATIONS):
                return
            if version:
                self._keep_copy(connection, version)
            connection.execute("PRAGMA foreign_keys = OFF")
            connection.execute("BEGIN IMMEDIATE")
            for number in range(self._version(connection), len(MIGRATIONS)):
                for statement in split_statements(MIGRATIONS[number]):
                    connection.execute(statement)
                connection.execute(f"PRAGMA user_version = {number + 1}")
            if rows(connection, "PRAGMA foreign_key_check"):
                raise LibraryError(
                    f"The library {self.path} could not be updated. Nothing was changed.", "update_failed"
                )
            connection.execute("COMMIT")

    def _version(self, connection: sqlite3.Connection) -> int:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            raise LibraryError(
                f"The library {self.path} was written by a newer version of VoiceNotes.", "library_too_new"
            )
        return version

    def _keep_copy(self, connection: sqlite3.Connection, version: int) -> None:
        unfinished = self.path.with_name(f"{self.path.stem}.unfinished")
        unfinished.unlink(missing_ok=True)
        with closing(sqlite3.connect(unfinished)) as copy:
            connection.backup(copy)
        unfinished.replace(self.path.with_name(f"{self.path.stem}{COPY_ENDING.format(version)}"))

    def forget_copies(self, moment: datetime) -> None:
        for copy in self.path.parent.glob(f"{self.path.stem}{COPY_ENDING.format('*')}"):
            if copy.stat().st_mtime < moment.timestamp():
                copy.unlink()

    def scrub(self) -> None:
        for table in SEARCH_TABLES:
            pages, busy = -PAGES_PER_STEP, True
            while busy:
                with self.write() as connection:
                    before = connection.total_changes
                    connection.execute(f"INSERT INTO {table} ({table}, rank) VALUES ('merge', ?)", (pages,))
                    busy = connection.total_changes - before > 1
                pages = PAGES_PER_STEP
        with self._write_lock:
            connection = self._borrow()
            try:
                connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                self._give_back(connection)

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        connection = self._borrow()
        try:
            connection.execute("BEGIN")
            yield connection
        finally:
            if connection.in_transaction:
                connection.execute("COMMIT")
            self._give_back(connection)

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        with self._write_lock:
            connection = self._borrow()
            try:
                connection.execute("BEGIN IMMEDIATE")
                yield connection
                connection.execute("COMMIT")
            except BaseException:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise
            finally:
                self._give_back(connection)

    def _borrow(self) -> sqlite3.Connection:
        with self._pool_lock:
            if self._closed:
                raise LibraryError("The library is closed.", "library_closed")
            if self._idle:
                return self._idle.pop()
        return self._open()

    def _give_back(self, connection: sqlite3.Connection) -> None:
        with self._pool_lock:
            if not self._closed and len(self._idle) < IDLE_CONNECTIONS:
                self._idle.append(connection)
                return
        connection.close()

    def close(self) -> None:
        with self._pool_lock:
            self._closed = True
            idle, self._idle = self._idle, []
        for connection in idle:
            connection.close()


def split_statements(script: str) -> Iterator[str]:
    statement = ""
    for line in script.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            yield statement.strip()
            statement = ""


def insert(connection: sqlite3.Connection, table: str, **values: object) -> int:
    columns = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    cursor = connection.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})", tuple(values.values()))
    return int(cursor.lastrowid or 0)


def update(connection: sqlite3.Connection, table: str, row_id: int, **values: object) -> None:
    columns = ", ".join(f"{name} = ?" for name in values)
    connection.execute(f"UPDATE {table} SET {columns} WHERE id = ?", (*values.values(), row_id))


def rows(connection: sqlite3.Connection, sql: str, parameters: Sequence[object] = ()) -> list[sqlite3.Row]:
    return connection.execute(sql, parameters).fetchall()
