"""Run Alembic migrations from inside the app (no alembic.ini needed).

A run is all or nothing. The Python SQLite driver, in the mode the app uses it, opens
no transaction before `CREATE TABLE` and the like, so a migration that stopped half way
used to leave tables behind without a version row, and the next start failed on "table
already exists". `migration_connection` therefore takes one connection out of that mode
for the length of a run and opens the transaction itself. Only this connection is
touched: the sessions of the app keep the driver's usual behavior.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine

from bububook.core.settings import REPO_ROOT

ALEMBIC_DIR = REPO_ROOT / "backend" / "alembic"


class MigrationError(RuntimeError):
    """A migration left rows that point at nothing; the run was rolled back."""


def alembic_config() -> Config:
    config = Config()
    # Config values go through ConfigParser interpolation, so a literal % is doubled.
    config.set_main_option("script_location", str(ALEMBIC_DIR).replace("%", "%%"))
    config.set_main_option("path_separator", "os")
    return config


def _run_on_driver(driver: sqlite3.Connection, statement: str) -> list[tuple[object, ...]]:
    # Connection setup, like the foreign key switch in `core/db.py`: not query SQL.
    cursor = driver.cursor()
    try:
        cursor.execute(statement)
        return [tuple(row) for row in cursor.fetchall()]
    finally:
        cursor.close()


@contextmanager
def migration_connection(engine: Engine) -> Iterator[Connection]:
    """A connection inside one transaction that also holds schema changes.

    Committed when the block ends, rolled back as a whole when it raises.

    On SQLite the foreign key checks are off while the block runs, as the SQLite manual
    asks for a table that is rebuilt (Alembic's batch mode: new table, copy, drop, rename).
    With the checks on, dropping the old table fails or cascades into the tables that
    point at it. The rows are checked before the commit instead: a run that leaves a
    row pointing at nothing is rolled back.
    """
    with engine.connect() as connection:
        driver = connection.connection.driver_connection
        if not isinstance(driver, sqlite3.Connection):
            # PostgreSQL keeps schema changes inside a transaction by itself.
            with connection.begin():
                yield connection
            return
        previous_mode = driver.isolation_level
        # The driver stops managing transactions on this connection; `BEGIN` is ours.
        driver.isolation_level = None
        try:
            # The switch does nothing inside a transaction, so it comes first.
            _run_on_driver(driver, "PRAGMA foreign_keys=OFF")
            dangling_before = set(_run_on_driver(driver, "PRAGMA foreign_key_check"))
            with connection.begin():
                connection.exec_driver_sql("BEGIN")
                yield connection
                dangling = set(_run_on_driver(driver, "PRAGMA foreign_key_check"))
                if dangling - dangling_before:
                    raise MigrationError("a migration left rows that point at a missing row")
        finally:
            if driver.in_transaction:
                driver.rollback()
            _run_on_driver(driver, "PRAGMA foreign_keys=ON")
            driver.isolation_level = previous_mode


def upgrade_database(engine: Engine, revision: str = "head") -> None:
    """Bring the database to `revision`. Safe to call on every start."""
    config = alembic_config()
    with migration_connection(engine) as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)


def downgrade_database(engine: Engine, revision: str) -> None:
    config = alembic_config()
    with migration_connection(engine) as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, revision)
