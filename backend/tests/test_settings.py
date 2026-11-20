from pathlib import Path

import pytest
from pydantic import ValidationError

from bububook.core.settings import REPO_ROOT, Settings

ENV_NAMES = (
    "BUBU_PORT",
    "BUBU_HOST",
    "BUBU_AI_PROVIDER",
    "BUBU_AI_MODEL",
    "BUBU_DATA_DIR",
    "BUBU_TIPS_BASE_URL",
)


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None)
    assert settings.port == 8787
    assert settings.host == "127.0.0.1"
    assert settings.ai_provider == "none"
    assert settings.ai_model == ""
    assert settings.tips_base_url == ""
    assert settings.db_path == REPO_ROOT / "data" / "bububook.db"


def test_relative_paths_do_not_depend_on_the_working_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BUBU_DATA_DIR", "./data")
    monkeypatch.setenv("BUBU_FRONTEND_DIST", "frontend/dist")
    settings = Settings(_env_file=None)
    assert settings.data_dir == REPO_ROOT / "data"
    assert settings.frontend_dist == REPO_ROOT / "frontend" / "dist"
    assert Settings(_env_file=None).data_dir.is_absolute()


def test_reads_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BUBU_PORT", "9000")
    monkeypatch.setenv("BUBU_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("BUBU_AI_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://example.test:1234")
    settings = Settings(_env_file=None)
    assert settings.port == 9000
    assert settings.data_dir == tmp_path
    assert settings.ai_provider == "ollama"
    assert settings.ollama_base_url == "http://example.test:1234"


def test_rejects_unknown_ai_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUBU_AI_PROVIDER", "skynet")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_ensure_data_dirs(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    settings.ensure_data_dirs()
    assert settings.inbox_dir.is_dir()
    assert settings.processed_dir.is_dir()
    assert settings.failed_dir.is_dir()


def test_the_api_key_is_a_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    # P0-L6: the key must not show in a repr, a dump, or a traceback of the settings.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "kunci-uji-abc")
    settings = Settings(_env_file=None)
    assert "kunci-uji-abc" not in repr(settings)
    assert "kunci-uji-abc" not in str(settings.model_dump())
    assert "kunci-uji-abc" not in settings.model_dump_json()
    assert settings.anthropic_api_key.get_secret_value() == "kunci-uji-abc"


def test_database_url_is_the_sqlite_file_in_the_data_folder(tmp_path: Path) -> None:
    # P1-L4: the app, the command line, and Alembic all open this one URL.
    folder = tmp_path / "folder dengan spasi"
    settings = Settings(_env_file=None, data_dir=folder)
    assert settings.database_url.get_backend_name() == "sqlite"
    assert settings.database_url.database == str(folder / "bububook.db")
