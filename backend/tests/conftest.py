"""Shared fixtures. Tests never touch the real data/ or samples/ folders."""

import socket
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from bububook.core.db import make_engine, make_session_factory, sqlite_url
from bububook.core.migrations import upgrade_database
from bububook.core.settings import Settings
from bububook.main import create_app
from bububook.services.seed import seed_database

ENV_NAMES = (
    "BUBU_DATA_DIR",
    "BUBU_HOST",
    "BUBU_PORT",
    "BUBU_TIPS_BASE_URL",
    "BUBU_AI_PROVIDER",
    "BUBU_AI_MODEL",
    "BUBU_FRONTEND_DIST",
    "BUBU_CONTENT_DIR",
    "BUBU_MASCOTS_DIR",
    "BUBU_WATCH_INBOX",
    "ANTHROPIC_API_KEY",
    "OLLAMA_BASE_URL",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """The developer's own shell configuration never leaks into a test."""
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test can never reach the network: only this machine may be connected to.

    AI providers are tested with mocked responses. A test that forgets the mock fails
    here instead of calling a real service.
    """
    real_connect = socket.socket.connect

    def guarded(sock: socket.socket, address: Any) -> None:
        host = address[0] if isinstance(address, tuple) else address
        if isinstance(host, str) and host not in {"127.0.0.1", "::1", "localhost"}:
            raise RuntimeError("tests must not open network connections")
        real_connect(sock, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings isolated from the local environment and .env file."""
    return Settings(
        _env_file=None,
        data_dir=tmp_path / "data",
        frontend_dist=tmp_path / "dist",
        # Tips Keuangan links: a test writes its own links.json here.
        content_dir=tmp_path / "content",
        # The inbox watcher has its own tests; everywhere else it would only add threads.
        watch_inbox=False,
    )


@pytest.fixture
def built_frontend(settings: Settings) -> Path:
    """A tiny fake frontend build."""
    dist = settings.frontend_dist
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(
        '<!doctype html><html lang="id"><body><div id="root"></div></body></html>',
        encoding="utf-8",
    )
    (dist / "assets" / "app.js").write_text('console.log("bubu")', encoding="utf-8")
    return dist


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    """A fresh SQLite database brought to the latest schema by the migrations."""
    # The folder name has a space on purpose: paths like that must keep working.
    folder = tmp_path / "db folder"
    folder.mkdir()
    db_engine = make_engine(sqlite_url(folder / "test.db"))
    upgrade_database(db_engine)
    yield db_engine
    db_engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """A session on a migrated database with no seed data."""
    with make_session_factory(engine)() as db_session:
        yield db_session


@pytest.fixture
def seeded(session: Session) -> Session:
    """A session on a database with the default strategy and categories."""
    seed_database(session)
    return session
