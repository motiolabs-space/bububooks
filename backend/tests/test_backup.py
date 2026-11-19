"""Backup download and the request size limit."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from bububook.api.imports import MAX_UPLOAD_BYTES
from bububook.core.settings import Settings
from bububook.services.backup import write_backup
from bububook.services.errors import DomainError
from tests.ledger_fixtures import income, pin_today
from tests.local_client import local_client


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
    from bububook.main import create_app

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
    assert nonsense.status_code == 413
    # An ordinary request is untouched.
    assert client.get("/api/health").status_code == 200
