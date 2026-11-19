"""Backup of the database as one consistent file (PRD F8 "export and backup").

The copy is made with the SQLite backup API of the driver connection, so it is whole
even while the app is writing. No SQL is involved. A database that is not SQLite has
its own backup tools, so the request is refused with a clear message.
"""

import sqlite3
from pathlib import Path

from sqlalchemy import Engine

from bububook.services.errors import DomainError

MSG_NOT_SQLITE = (
    "Cadangan otomatis hanya tersedia untuk basis data SQLite. "
    "Gunakan alat cadangan basis datamu sendiri."
)


def write_backup(engine: Engine, target: Path) -> None:
    """Write a consistent copy of the database to `target` (a new file)."""
    if engine.dialect.name != "sqlite":
        raise DomainError(MSG_NOT_SQLITE)
    pooled = engine.raw_connection()
    try:
        source = pooled.driver_connection
        if not isinstance(source, sqlite3.Connection):
            raise DomainError(MSG_NOT_SQLITE)
        destination = sqlite3.connect(target)
        try:
            source.backup(destination)
        finally:
            destination.close()
    finally:
        pooled.close()
