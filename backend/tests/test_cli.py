from collections.abc import Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bububook.cli import app
from bububook.core.settings import get_settings

runner = CliRunner()


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    monkeypatch.chdir(tmp_path)  # no .env is picked up
    monkeypatch.setenv("BUBU_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("BUBU_FRONTEND_DIST", str(tmp_path / "dist"))
    monkeypatch.setenv("BUBU_PORT", "8787")
    monkeypatch.setenv("BUBU_HOST", "127.0.0.1")
    monkeypatch.setenv("BUBU_AI_PROVIDER", "none")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_help_lists_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "start" in result.output
    assert "doctor" in result.output


def test_doctor_reports_missing_frontend() -> None:
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "[!!] Tampilan sudah dibangun" in result.output
    assert "Penyedia AI: none" in result.output


def test_start_runs_uvicorn_with_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[dict[str, object]] = []

    def fake_run(target: str, **kwargs: object) -> None:
        calls.append({"target": target, **kwargs})

    monkeypatch.setattr("uvicorn.run", fake_run)
    result = runner.invoke(app, ["start", "--port", "9123"])
    assert result.exit_code == 0
    assert calls == [
        {
            "target": "bububook.main:create_app",
            "factory": True,
            "host": "127.0.0.1",
            "port": 9123,
            "reload": False,
        }
    ]
    assert (tmp_path / "data" / "inbox").is_dir()
