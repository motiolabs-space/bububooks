from collections.abc import Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bububook.cli import app
from bububook.core.hosts import allowed_hosts
from bububook.core.settings import get_settings
from tests.import_fixtures import OVERLAP_CSV, SIMPLE_CSV, write_text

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
    assert "import" in result.output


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


def test_start_with_a_host_option_tells_the_app_which_address_it_listens_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Registered with monkeypatch first, so the value the command sets is undone.
    monkeypatch.setenv("BUBU_HOST", "127.0.0.1")
    get_settings.cache_clear()
    seen: list[str] = []

    def fake_run(target: str, **kwargs: object) -> None:
        # What `create_app` will read when uvicorn builds the app.
        seen.append(get_settings().host)
        assert kwargs["host"] == "10.8.0.1"

    monkeypatch.setattr("uvicorn.run", fake_run)
    result = runner.invoke(app, ["start", "--host", "10.8.0.1"])
    assert result.exit_code == 0, result.output
    assert seen == ["10.8.0.1"]
    assert "10.8.0.1" in allowed_hosts(get_settings().allowed_hosts, get_settings().host)
    get_settings.cache_clear()


def test_start_with_a_port_option_tells_the_app_which_port_it_listens_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """E2E round 2, C4: Pengaturan showed 8787 on an app started with `--port 8799`."""
    # Registered with monkeypatch first, so the value the command sets is undone.
    monkeypatch.setenv("BUBU_PORT", "8787")
    get_settings.cache_clear()
    seen: list[int] = []

    def fake_run(target: str, **kwargs: object) -> None:
        from bububook.main import create_app
        from tests.local_client import local_client

        # What uvicorn does next: build the app from the settings, then serve it.
        with local_client(create_app()) as client:
            seen.append(client.get("/api/settings").json()["port"])
        assert kwargs["port"] == 8799

    monkeypatch.setattr("uvicorn.run", fake_run)
    result = runner.invoke(app, ["start", "--port", "8799"])
    assert result.exit_code == 0, result.output
    assert seen == [8799]
    get_settings.cache_clear()


def test_doctor_says_its_port_is_the_configured_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUBU_PORT", "9345")
    get_settings.cache_clear()
    result = runner.invoke(app, ["doctor"])
    assert "Port bawaan untuk `bububook start`: 9345 (BUBU_PORT atau --port)" in result.output
    get_settings.cache_clear()


def _capture_uvicorn(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr("uvicorn.run", lambda target, **kwargs: calls.append(kwargs))
    return calls


def test_start_takes_the_port_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUBU_PORT", "9345")
    get_settings.cache_clear()
    calls = _capture_uvicorn(monkeypatch)
    result = runner.invoke(app, ["start"])
    assert result.exit_code == 0, result.output
    assert calls[0]["port"] == 9345
    assert "BubuBook berjalan di http://127.0.0.1:9345" in result.output
    # The default address is this machine only: nothing to warn about.
    assert "[!!]" not in result.output


@pytest.mark.parametrize("port", ["0", "65536", "99999", "-1"])
def test_start_refuses_a_port_out_of_range(monkeypatch: pytest.MonkeyPatch, port: str) -> None:
    calls = _capture_uvicorn(monkeypatch)
    result = runner.invoke(app, ["start", "--port", port])
    assert result.exit_code == 2
    assert calls == []
    assert "Traceback" not in result.output


@pytest.mark.parametrize(
    ("host", "url"),
    [("0.0.0.0", "http://0.0.0.0:8787"), ("10.8.0.1", "http://10.8.0.1:8787")],
)
def test_start_prints_the_real_address_and_warns_when_others_can_reach_it(
    monkeypatch: pytest.MonkeyPatch, host: str, url: str
) -> None:
    monkeypatch.setenv("BUBU_HOST", "127.0.0.1")
    _capture_uvicorn(monkeypatch)
    result = runner.invoke(app, ["start", "--host", host])
    assert result.exit_code == 0, result.output
    assert f"BubuBook berjalan di {url}" in result.output
    assert "localhost" not in result.output
    assert "[!!]" in result.output
    assert "tidak punya login" in " ".join(result.output.split())
    get_settings.cache_clear()


@pytest.mark.parametrize(
    ("host", "url"),
    [
        ("localhost", "http://localhost:8787"),
        ("127.0.0.1", "http://127.0.0.1:8787"),
        ("::1", "http://[::1]:8787"),
    ],
)
def test_start_on_a_loopback_address_does_not_warn(
    monkeypatch: pytest.MonkeyPatch, host: str, url: str
) -> None:
    monkeypatch.setenv("BUBU_HOST", "127.0.0.1")
    _capture_uvicorn(monkeypatch)
    result = runner.invoke(app, ["start", "--host", host])
    assert result.exit_code == 0, result.output
    assert f"BubuBook berjalan di {url}" in result.output
    assert "[!!]" not in result.output
    get_settings.cache_clear()


def test_a_public_address_from_the_environment_warns_too(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUBU_HOST", "0.0.0.0")
    get_settings.cache_clear()
    _capture_uvicorn(monkeypatch)
    result = runner.invoke(app, ["start"])
    assert "[!!]" in result.output


def test_doctor_with_a_built_frontend(tmp_path: Path) -> None:
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "index.html").write_text("<!doctype html>", encoding="utf-8")
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.output
    assert "[OK] Tampilan sudah dibangun" in result.output
    assert "npm run build" not in result.output
    assert "[!!]" not in result.output


def test_doctor_never_prints_the_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUBU_AI_PROVIDER", "anthropic")
    monkeypatch.setenv("BUBU_AI_MODEL", "model-contoh")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "kunci-uji-123")
    get_settings.cache_clear()
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.output
    assert "Penyedia AI: anthropic" in result.output
    assert "kunci-uji-123" not in result.output
    assert "kunci-uji-123" not in repr(get_settings())


def test_python_dash_m_runs_the_same_command_line(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-m", "bububook", "doctor"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=tmp_path,
        env=dict(os.environ),
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "BubuBook versi" in result.stdout
    assert f"Folder data: {(tmp_path / 'data').resolve()}" in result.stdout


def _transaction_count(tmp_path: Path) -> int:
    from sqlalchemy import func, select

    from bububook.core.db import make_engine, make_session_factory, sqlite_url
    from bububook.models import Transaction

    engine = make_engine(sqlite_url(tmp_path / "data" / "bububook.db"))
    try:
        with make_session_factory(engine)() as session:
            return session.scalar(select(func.count()).select_from(Transaction)) or 0
    finally:
        engine.dispose()


def test_import_a_file_twice_adds_rows_once_and_keeps_the_original(tmp_path: Path) -> None:
    source = write_text(tmp_path / "unduhan" / "mutasi.csv", SIMPLE_CSV)
    first = runner.invoke(app, ["import", str(source)])
    assert first.exit_code == 0, first.output
    assert "[OK] mutasi.csv: 4 transaksi baru, 0 duplikat dilewati." in first.output
    second = runner.invoke(app, ["import", str(source)])
    assert second.exit_code == 0, second.output
    assert "sudah pernah diimpor" in second.output
    assert _transaction_count(tmp_path) == 4
    # The user's own file is never moved; the copy went to processed/.
    assert source.read_text(encoding="utf-8") == SIMPLE_CSV
    assert len(list((tmp_path / "data" / "processed").iterdir())) == 1
    assert list((tmp_path / "data" / "pending").iterdir()) == []


def test_import_without_a_path_takes_the_inbox(tmp_path: Path) -> None:
    write_text(tmp_path / "data" / "inbox" / "a.csv", SIMPLE_CSV)
    write_text(tmp_path / "data" / "inbox" / "b.csv", OVERLAP_CSV)
    result = runner.invoke(app, ["import"])
    assert result.exit_code == 0, result.output
    assert "a.csv: 4 transaksi baru" in result.output
    assert "b.csv: 2 transaksi baru, 2 duplikat dilewati." in result.output
    assert list((tmp_path / "data" / "inbox").iterdir()) == []
    assert "Tidak ada berkas" in runner.invoke(app, ["import"]).output


def test_import_a_folder_reports_failures_with_exit_code_1(tmp_path: Path) -> None:
    folder = tmp_path / "unduhan"
    write_text(folder / "a.csv", SIMPLE_CSV)
    write_text(folder / "catatan.json", "{}")
    result = runner.invoke(app, ["import", str(folder)])
    assert result.exit_code == 1
    assert "[OK] a.csv" in result.output
    assert "[!!] catatan.json: gagal." in result.output
    assert sorted(path.name for path in folder.iterdir()) == ["a.csv", "catatan.json"]


def test_import_missing_path_and_unknown_account(tmp_path: Path) -> None:
    missing = runner.invoke(app, ["import", str(tmp_path / "tidak-ada.csv")])
    assert missing.exit_code == 1
    assert "tidak ditemukan" in missing.output
    source = write_text(tmp_path / "mutasi.csv", SIMPLE_CSV)
    unknown = runner.invoke(app, ["import", str(source), "--account", "99"])
    assert unknown.exit_code == 1
    assert "Akun tidak ditemukan." in unknown.output
    assert list((tmp_path / "data" / "pending").iterdir()) == []


# --- AI settings and categorize -----------------------------------------------------------


@pytest.mark.parametrize("command", [["start"], ["import"], ["categorize"], ["doctor"]])
def test_a_provider_without_a_model_stops_every_command_with_a_clear_message(
    monkeypatch: pytest.MonkeyPatch, command: list[str]
) -> None:
    monkeypatch.setenv("BUBU_AI_PROVIDER", "ollama")
    monkeypatch.setattr("uvicorn.run", lambda *args, **kwargs: pytest.fail("must not start"))
    get_settings.cache_clear()
    result = runner.invoke(app, command)
    assert result.exit_code == 1
    assert "BUBU_AI_MODEL masih kosong" in result.output
    assert "Traceback" not in result.output


def test_categorize_without_ai_ignores_a_broken_ai_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BUBU_AI_PROVIDER", "anthropic")
    get_settings.cache_clear()
    result = runner.invoke(app, ["categorize", "--no-ai"])
    assert result.exit_code == 0, result.output
    assert "[OK] 0 transaksi diperiksa" in result.output


def test_categorize_command_reports_counts(tmp_path: Path) -> None:
    source = write_text(tmp_path / "mutasi.csv", SIMPLE_CSV)
    assert runner.invoke(app, ["import", str(source)]).exit_code == 0
    pending = runner.invoke(app, ["categorize"])
    assert pending.exit_code == 0, pending.output
    assert "[OK] 1 transaksi diperiksa: 0 lewat aturan, 0 lewat kata kunci, 0 lewat AI" in (
        pending.output
    )
    everything = runner.invoke(app, ["categorize", "--all"])
    assert "[OK] 4 transaksi diperiksa: 0 lewat aturan, 3 lewat kata kunci" in everything.output


def _checkins(tmp_path: Path) -> list[tuple[str, str]]:
    from sqlalchemy import select

    from bububook.core.db import make_engine, make_session_factory, sqlite_url
    from bububook.models import DailyCheckin

    engine = make_engine(sqlite_url(tmp_path / "data" / "bububook.db"))
    try:
        with make_session_factory(engine)() as session:
            rows = session.execute(select(DailyCheckin.date, DailyCheckin.kind)).all()
            return sorted((day.isoformat(), str(kind.value)) for day, kind in rows)
    finally:
        engine.dispose()


def test_an_import_from_the_command_line_feeds_bubu_on_the_day_it_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No request, so no pinned date: the day comes from `checkins.current_day`."""
    import datetime as dt

    from bububook.services import checkins

    monkeypatch.setattr(checkins, "current_day", lambda: dt.date(2031, 3, 9))
    source = write_text(tmp_path / "unduhan" / "mutasi.csv", SIMPLE_CSV)
    assert runner.invoke(app, ["import", str(source)]).exit_code == 0
    # One row, for the day of the import, not for the dates inside the file.
    assert _checkins(tmp_path) == [("2031-03-09", "recorded")]

    # The same file again brings nothing new, so the next day is not a record.
    monkeypatch.setattr(checkins, "current_day", lambda: dt.date(2031, 3, 10))
    assert runner.invoke(app, ["import", str(source)]).exit_code == 0
    assert _checkins(tmp_path) == [("2031-03-09", "recorded")]

    # New rows on a later day are a record of that day.
    monkeypatch.setattr(checkins, "current_day", lambda: dt.date(2031, 3, 11))
    other = write_text(tmp_path / "unduhan" / "lain.csv", OVERLAP_CSV)
    assert runner.invoke(app, ["import", str(other)]).exit_code == 0
    assert _checkins(tmp_path) == [("2031-03-09", "recorded"), ("2031-03-11", "recorded")]
