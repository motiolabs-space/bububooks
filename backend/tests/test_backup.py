"""Backup download and the request size limit."""

import os
import sqlite3
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine

from bububook.api.imports import MAX_UPLOAD_BYTES
from bububook.core.settings import Settings
from bububook.main import create_app
from bububook.models import Base
from bububook.services import backup as backup_service
from bububook.services.backup import MSG_NOT_SQLITE, write_backup
from bububook.services.errors import DomainError
from bububook.services.imports import staging_path
from tests.ledger_fixtures import expense, income, pin_today
from tests.local_client import LOCAL_URL, local_client


def test_backup_is_a_whole_sqlite_copy_with_the_users_rows(
    client: TestClient, app_settings: Settings, tmp_path: Path
) -> None:
    pin_today(client)
    income(client, 10_000_000, "2026-11-01", description="Gaji November")

    response = client.get("/api/backup")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/vnd.sqlite3"
    assert 'filename="bububook-cadangan-' in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "no-store"
    assert response.content.startswith(b"SQLite format 3\x00")

    copy = tmp_path / "restored.db"
    copy.write_bytes(response.content)
    connection = sqlite3.connect(copy)
    try:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        rows = connection.execute("SELECT amount, description FROM transactions").fetchall()
        allocations = connection.execute("SELECT COUNT(*) FROM income_allocations").fetchone()
    finally:
        connection.close()
    assert rows == [(10_000_000, "Gaji November")]
    assert allocations == (4,)

    # Nothing is left behind in the data folder, and the app keeps working.
    assert list(app_settings.pending_dir.iterdir()) == []
    assert client.get("/api/transactions").json()["total"] == 1


def test_a_restored_backup_starts_as_the_same_book(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    pin_today(client)
    income(client, 2_500_000, "2026-11-03", description="Proyek sampingan")
    backup = client.get("/api/backup").content

    restored = Settings(
        _env_file=None,
        data_dir=tmp_path / "restored-data",
        frontend_dist=settings.frontend_dist,
        content_dir=settings.content_dir,
        watch_inbox=False,
    )
    restored.ensure_data_dirs()
    restored.db_path.write_bytes(backup)
    with local_client(create_app(restored)) as second:
        items = second.get("/api/transactions").json()["items"]
    assert [(item["amount"], item["description"]) for item in items] == [
        (2_500_000, "Proyek sampingan")
    ]


def test_backup_is_refused_for_a_database_that_is_not_sqlite(tmp_path: Path) -> None:
    class NotSqlite:
        name = "postgresql"

    engine = create_engine("sqlite://")
    engine.dialect = NotSqlite()  # type: ignore[assignment]
    with pytest.raises(DomainError) as error:
        write_backup(engine, tmp_path / "x.db")
    assert "SQLite" in error.value.message
    assert not (tmp_path / "x.db").exists()


def test_a_request_that_announces_a_huge_body_is_refused_before_it_is_read(
    client: TestClient,
) -> None:
    def body() -> Iterator[bytes]:
        raise AssertionError("the body must not be read")
        yield b""

    response = client.post(
        "/api/imports",
        content=body(),
        headers={
            "Content-Length": str(MAX_UPLOAD_BYTES + 2 * 1024 * 1024),
            "Content-Type": "multipart/form-data; boundary=x",
        },
    )
    assert response.status_code == 413
    assert "terlalu besar" in response.json()["detail"]

    nonsense = client.post("/api/accounts", content=b"{}", headers={"Content-Length": "abc"})
    # Not a size at all: the request is malformed, and the answer says so (P7-L10).
    assert nonsense.status_code == 400
    assert "Content-Length" in nonsense.json()["detail"]
    assert "terlalu besar" not in nonsense.json()["detail"]
    # An ordinary request is untouched.
    assert client.get("/api/health").status_code == 200


# --- review fixes (Phase 7 M5) ----------------------------------------------------------------


def _open(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path, timeout=5)


def test_the_file_name_carries_the_pinned_day(client: TestClient) -> None:
    pin_today(client)
    response = client.get("/api/backup")
    assert (
        response.headers["content-disposition"]
        == 'attachment; filename="bububook-cadangan-2026-11-19.db"'
    )


def test_the_backup_holds_every_table_with_every_row(
    client: TestClient, app_settings: Settings, tmp_path: Path
) -> None:
    pin_today(client)
    income(client, 10_000_000, "2026-11-01", description="Gaji November")
    expense(client, 250_000, "2026-11-02")
    copy = tmp_path / "copy.db"
    copy.write_bytes(client.get("/api/backup").content)

    def counts(path: Path) -> dict[str, int]:
        connection = _open(path)
        try:
            names = [
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
                )
            ]
            return {
                name: connection.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
                for name in names
            }
        finally:
            connection.close()

    in_backup = counts(copy)
    assert set(in_backup) >= set(Base.metadata.tables) | {"alembic_version"}
    assert in_backup == counts(app_settings.db_path)
    assert in_backup["transactions"] == 2
    assert in_backup["funds"] > 0 and in_backup["categories"] > 0
    # The indexes come along too: a restored book is as fast as the original.
    connection = _open(copy)
    try:
        indexes = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    finally:
        connection.close()
    assert "ix_transactions_is_emergency_date" in indexes


def test_a_backup_taken_while_a_write_is_in_flight_is_whole(
    client: TestClient, app_settings: Settings, tmp_path: Path
) -> None:
    """The reason the SQLite backup API is used: a plain file copy could be torn."""
    pin_today(client)
    income(client, 10_000_000, "2026-11-01", description="Gaji November")
    writer = _open(app_settings.db_path)
    writer.isolation_level = None
    try:
        writer.execute("BEGIN IMMEDIATE")
        writer.execute("UPDATE transactions SET description = 'belum disimpan'")
        writer.execute("DELETE FROM income_allocations")
        # The write is open and not committed while the download runs.
        response = client.get("/api/backup")
        assert response.status_code == 200
        assert writer.in_transaction
        writer.execute("ROLLBACK")
    finally:
        writer.close()

    copy = tmp_path / "selama-menulis.db"
    copy.write_bytes(response.content)
    connection = _open(copy)
    try:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        # Only what was committed: the half-done change is not in the copy.
        assert connection.execute("SELECT description FROM transactions").fetchall() == [
            ("Gaji November",)
        ]
        assert connection.execute("SELECT COUNT(*) FROM income_allocations").fetchone() == (4,)
    finally:
        connection.close()
    assert list(app_settings.pending_dir.iterdir()) == []


def test_the_endpoint_fails_cleanly_on_a_database_that_is_not_sqlite(
    client: TestClient, app_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    class NotSqlite:
        name = "postgresql"

    other = create_engine("sqlite://")
    other.dialect = NotSqlite()  # type: ignore[assignment]
    # Only the backup reads `app.state.engine`; requests keep their own sessions.
    monkeypatch.setattr(client.app.state, "engine", other)  # type: ignore[attr-defined]
    response = client.get("/api/backup")
    assert response.status_code == 400
    assert response.json() == {"detail": MSG_NOT_SQLITE}
    assert "SQLite" in MSG_NOT_SQLITE
    assert response.headers["content-type"] == "application/json"
    assert list(app_settings.pending_dir.iterdir()) == []


def test_a_driver_connection_that_is_not_sqlite_is_refused_and_released(tmp_path: Path) -> None:
    released: list[bool] = []

    class Pooled:
        driver_connection = object()

        def close(self) -> None:
            released.append(True)

    class Dialect:
        name = "sqlite"

    class OtherDriver:
        dialect = Dialect()

        def raw_connection(self) -> Pooled:
            return Pooled()

    with pytest.raises(DomainError) as error:
        write_backup(OtherDriver(), tmp_path / "x.db")  # type: ignore[arg-type]
    assert error.value.message == MSG_NOT_SQLITE
    assert released == [True]
    assert not (tmp_path / "x.db").exists()


@pytest.mark.parametrize("failure", [DomainError("Tidak bisa."), OSError("disk full")])
def test_the_staging_copy_is_removed_when_the_backup_fails_half_way(
    app_settings: Settings, monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    def half_written(engine: Engine, target: Path) -> None:
        target.write_bytes(b"SQLite format 3\x00 half")
        raise failure

    with TestClient(
        create_app(app_settings), base_url=LOCAL_URL, raise_server_exceptions=False
    ) as failing:
        with monkeypatch.context() as patch:
            patch.setattr(backup_service, "write_backup", half_written)
            response = failing.get("/api/backup")
        assert response.status_code == (400 if isinstance(failure, DomainError) else 500)
        assert b"SQLite format 3" not in response.content
        assert "disk full" not in response.text
        assert list(app_settings.pending_dir.iterdir()) == []
        # The next download works again.
        assert failing.get("/api/backup").status_code == 200
        assert list(app_settings.pending_dir.iterdir()) == []


def test_a_copy_left_by_a_stopped_run_is_removed_at_the_next_start(
    app_settings: Settings,
) -> None:
    left_over = staging_path(app_settings, "backup.db")
    left_over.write_bytes(b"old copy")
    # Older than a minute: a younger copy may belong to a command that is still running.
    long_ago = time.time() - 300
    os.utime(left_over, (long_ago, long_ago))
    waiting = app_settings.pending_dir / "menunggu-pemetaan.csv"
    waiting.write_text("Tanggal,Jumlah\n", encoding="utf-8")
    with local_client(create_app(app_settings)):
        assert not left_over.exists()
        # A file that waits for its column mapping is not a staging copy.
        assert waiting.exists()
