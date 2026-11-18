"""Shared fixtures. Tests never touch the real data/ or samples/ folders."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bububook.core.settings import Settings
from bububook.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings isolated from the local environment and .env file."""
    return Settings(
        _env_file=None,
        data_dir=tmp_path / "data",
        frontend_dist=tmp_path / "dist",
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
