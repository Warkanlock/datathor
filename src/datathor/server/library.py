from __future__ import annotations

import os
import sqlite3
import unicodedata
from contextlib import closing, contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

MAX_NAME = 80
_SCHEMA = """
CREATE TABLE IF NOT EXISTS specs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE,
    version INTEGER NOT NULL,
    seed TEXT NOT NULL,
    endpoints INTEGER NOT NULL,
    updated TEXT NOT NULL,
    spec TEXT NOT NULL
)
"""


class LibraryError(Exception):
    """The spec library is unavailable."""


class MissingSpecError(Exception):
    """The saved spec no longer exists."""


class ConflictError(Exception):
    """A spec changed or another operation is in progress."""


@dataclass(frozen=True)
class SavedSpec:
    id: int
    name: str
    version: int
    seed: int
    endpoints: int
    updated: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> SavedSpec:
        # Seeds can exceed the SQLite signed integer range.
        return cls(row["id"], row["name"], row["version"], int(row["seed"]), row["endpoints"], row["updated"])


def label(name: str) -> str:
    name = unicodedata.normalize("NFC", name.strip())
    if not name or len(name) > MAX_NAME or not name.isprintable():
        raise ValueError("Use 1 to 80 printable characters for the name.")
    return name


@contextmanager
def _database(*, create: bool = False) -> Iterator[sqlite3.Connection]:
    try:
        directory = os.environ.get("DATATHOR_HOME")
        home = Path(directory).expanduser() if directory else Path.home() / ".datathor"
        path = home / "specs.sqlite3"
        if create:
            home.mkdir(mode=0o700, parents=True, exist_ok=True)
            with suppress(FileExistsError):
                path.touch(mode=0o600, exist_ok=False)
        if path.is_symlink():
            raise LibraryError("Use a regular file for the spec library.")
        if not path.exists():
            raise MissingSpecError("Spec not found. Refresh the saved list.")
        if not path.is_file() or path.stat().st_nlink != 1:
            raise LibraryError("Use a regular file for the spec library.")
        with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=rw", uri=True)) as db, db:
            db.row_factory = sqlite3.Row
            if create:
                db.execute(_SCHEMA)
            yield db
    except sqlite3.IntegrityError as exc:
        raise ConflictError("This name is in use. Choose another name or replace the saved spec.") from exc
    except (OSError, sqlite3.Error, RuntimeError, ValueError) as exc:
        raise LibraryError("Cannot open or update the spec library. Check DATATHOR_HOME and its permissions.") from exc


def list_specs() -> list[SavedSpec]:
    try:
        with _database() as db:
            rows = db.execute("SELECT id, name, version, seed, endpoints, updated FROM specs ORDER BY updated DESC, id DESC")
            return [SavedSpec.from_row(row) for row in rows]
    except MissingSpecError:
        return []


def _entry(db: sqlite3.Connection, entry_id: int, version: int | None = None) -> sqlite3.Row:
    row = db.execute("SELECT * FROM specs WHERE id = ?", (entry_id,)).fetchone()
    if row is None:
        raise MissingSpecError("Spec not found. Refresh the saved list.")
    if version is not None and row["version"] != version:
        raise ConflictError("The saved spec changed. Refresh the saved list before continuing.")
    return row


def read_spec(entry_id: int, version: int | None = None) -> tuple[SavedSpec, str]:
    with _database() as db:
        row = _entry(db, entry_id, version)
        return SavedSpec.from_row(row), row["spec"]


def read_by_name(name: str) -> tuple[SavedSpec, str]:
    """Read the spec and seed together, even if another process replaces the entry."""
    key = label(name).lower()
    with _database() as db:
        row = db.execute("SELECT * FROM specs WHERE name_key = ?", (key,)).fetchone()
        if row is None:
            raise MissingSpecError("Spec not found. Refresh the saved list.")
        return SavedSpec.from_row(row), row["spec"]


def save_spec(name: str, text: str, seed: int, endpoints: int, target: tuple[int, int] | None) -> SavedSpec:
    # Match the dashboard's NFC normalization and String.toLowerCase().
    name = label(name)
    values = (name, name.lower(), text, str(seed), endpoints, datetime.now(UTC).isoformat())
    with _database(create=target is None) as db:
        if target is None:
            cursor = db.execute("INSERT INTO specs (name, name_key, spec, seed, endpoints, updated, version) VALUES (?, ?, ?, ?, ?, ?, 1)", values)
            entry_id = cursor.lastrowid
        else:
            entry_id, version = target
            db.execute("BEGIN IMMEDIATE")
            _entry(db, entry_id, version)
            db.execute("UPDATE specs SET name=?, name_key=?, spec=?, seed=?, endpoints=?, updated=?, version=version+1 WHERE id=?", (*values, entry_id))
        return SavedSpec.from_row(_entry(db, entry_id))


def delete_spec(entry_id: int, version: int) -> None:
    with _database() as db:
        db.execute("BEGIN IMMEDIATE")
        _entry(db, entry_id, version)
        db.execute("DELETE FROM specs WHERE id = ?", (entry_id,))
