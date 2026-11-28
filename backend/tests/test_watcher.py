"""Inbox watcher. Every wait has a short deadline, and every watcher is stopped."""

import datetime as dt
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from bububook.core.db import make_session_factory
from bububook.core.settings import Settings
from bububook.main import create_app
from bububook.models import Account, DailyCheckin, ImportFile, Transaction
from bububook.models.enums import AccountType, CheckinKind, ImportStatus
from bububook.services import checkins
from bububook.services.imports import (
    STATEMENTS_NOTE_NAME,
    ensure_statements_note,
    statement_account_id,
    statement_files,
)
from bububook.services.watcher import InboxWatcher
from tests.import_fixtures import OVERLAP_CSV, SIMPLE_CSV, write_text
from tests.local_client import local_client

DEADLINE_SECONDS = 15.0


def _wait_for(condition: Callable[[], bool], seconds: float = DEADLINE_SECONDS) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return condition()


@pytest.fixture
def factory(engine: Engine) -> sessionmaker[Session]:
    return make_session_factory(engine)


@pytest.fixture
def watcher(settings: Settings, factory: sessionmaker[Session]) -> Iterator[InboxWatcher]:
    settings.ensure_data_dirs()
    inbox_watcher = InboxWatcher(settings, factory, settle_seconds=0.05)
    yield inbox_watcher
    inbox_watcher.stop(timeout=5)
    assert not inbox_watcher.running


def _transactions(factory: sessionmaker[Session]) -> int:
    with factory() as session:
        return session.scalar(select(func.count()).select_from(Transaction)) or 0


def _imports(factory: sessionmaker[Session]) -> int:
    with factory() as session:
        return session.scalar(select(func.count()).select_from(ImportFile)) or 0


def _inbox_is_empty(settings: Settings) -> bool:
    return not any(settings.inbox_dir.iterdir())


def test_files_already_in_the_inbox_are_imported_on_start(
    watcher: InboxWatcher, settings: Settings, factory: sessionmaker[Session]
) -> None:
    write_text(settings.inbox_dir / "a.csv", SIMPLE_CSV)
    watcher.start()
    assert _wait_for(lambda: _transactions(factory) == 4 and _inbox_is_empty(settings))
    assert len(list(settings.processed_dir.iterdir())) == 1


def test_a_file_dropped_while_running_is_imported_and_dropping_it_again_adds_nothing(
    watcher: InboxWatcher, settings: Settings, factory: sessionmaker[Session]
) -> None:
    watcher.start()
    assert watcher.running
    write_text(settings.inbox_dir / "a.csv", SIMPLE_CSV)
    assert _wait_for(lambda: _transactions(factory) == 4 and _inbox_is_empty(settings))

    write_text(settings.inbox_dir / "a-lagi.csv", SIMPLE_CSV)
    assert _wait_for(lambda: _inbox_is_empty(settings))
    write_text(settings.inbox_dir / "b.csv", OVERLAP_CSV)
    assert _wait_for(lambda: _transactions(factory) == 6 and _inbox_is_empty(settings))
    assert _imports(factory) == 2


def test_temporary_files_are_left_alone(
    watcher: InboxWatcher, settings: Settings, factory: sessionmaker[Session]
) -> None:
    write_text(settings.inbox_dir / "unduhan.csv.part", SIMPLE_CSV)
    write_text(settings.inbox_dir / ".tersembunyi.csv", SIMPLE_CSV)
    watcher.start()
    write_text(settings.inbox_dir / "a.csv", SIMPLE_CSV)
    # The rows are committed before the file is moved away, so wait for both.
    assert _wait_for(
        lambda: _transactions(factory) == 4 and not (settings.inbox_dir / "a.csv").exists()
    )
    assert sorted(path.name for path in settings.inbox_dir.iterdir()) == [
        ".tersembunyi.csv",
        "unduhan.csv.part",
    ]
    assert _imports(factory) == 1


def test_a_bad_file_does_not_stop_the_watcher(
    watcher: InboxWatcher, settings: Settings, factory: sessionmaker[Session]
) -> None:
    watcher.start()
    write_text(settings.inbox_dir / "catatan.json", "{}")
    assert _wait_for(lambda: len(list(settings.failed_dir.iterdir())) == 1)
    write_text(settings.inbox_dir / "a.csv", SIMPLE_CSV)
    assert _wait_for(lambda: _transactions(factory) == 4)
    with factory() as session:
        statuses = session.scalars(select(ImportFile.status).order_by(ImportFile.id)).all()
    assert list(statuses) == [ImportStatus.FAILED, ImportStatus.PROCESSED]


def test_process_ignores_a_file_that_is_gone(watcher: InboxWatcher, settings: Settings) -> None:
    watcher.process(settings.inbox_dir / "tidak-ada.csv")


def test_a_file_from_the_inbox_feeds_bubu_on_the_day_it_is_imported(
    watcher: InboxWatcher,
    settings: Settings,
    factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The watcher has no request behind it: the day comes from `checkins.current_day`."""
    monkeypatch.setattr(checkins, "current_day", lambda: dt.date(2031, 3, 9))

    def days() -> list[tuple[dt.date, CheckinKind]]:
        with factory() as session:
            rows = session.execute(select(DailyCheckin.date, DailyCheckin.kind)).all()
            return sorted((day, kind) for day, kind in rows)

    write_text(settings.inbox_dir / "a.csv", SIMPLE_CSV)
    watcher.start()
    assert _wait_for(lambda: _transactions(factory) == 4 and _inbox_is_empty(settings))
    # The dates inside the file are from another month; only the import day counts.
    assert _wait_for(lambda: days() == [(dt.date(2031, 3, 9), CheckinKind.RECORDED)])


def test_start_twice_and_stop_twice_are_safe(watcher: InboxWatcher) -> None:
    before = threading.active_count()
    watcher.start()
    watcher.start()
    assert watcher.running
    watcher.stop(timeout=5)
    watcher.stop(timeout=5)
    assert not watcher.running
    assert _wait_for(lambda: threading.active_count() <= before, seconds=5)


def test_the_app_runs_the_watcher_and_stops_it_on_shutdown(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path / "data",
        frontend_dist=tmp_path / "dist",
        watch_inbox=True,
    )
    with local_client(create_app(settings)) as client:
        inbox_watcher = client.app.state.inbox_watcher  # type: ignore[attr-defined]
        assert inbox_watcher.running
        write_text(settings.inbox_dir / "a.csv", SIMPLE_CSV)
        assert _wait_for(
            lambda: [item["row_count"] for item in client.get("/api/imports").json()] == [4]
        )
    assert not inbox_watcher.running


def test_the_watcher_can_be_switched_off(client: TestClient) -> None:
    assert client.app.state.inbox_watcher is None  # type: ignore[attr-defined]


def _statement_files_left(settings: Settings) -> list[Path]:
    return [
        path
        for path in settings.statements_dir.rglob("*")
        if path.is_file() and path.name != STATEMENTS_NOTE_NAME
    ]


def _account(factory: sessionmaker[Session], name: str) -> int:
    with factory() as session:
        account = Account(name=name, type=AccountType.BANK)
        session.add(account)
        session.commit()
        return account.id


def _account_ids(factory: sessionmaker[Session]) -> list[int | None]:
    with factory() as session:
        return list(session.scalars(select(Transaction.account_id)))


def test_statements_already_in_the_folder_and_its_subfolders_are_imported_on_start(
    watcher: InboxWatcher, settings: Settings, factory: sessionmaker[Session]
) -> None:
    write_text(settings.statements_dir / "mutasi.csv", SIMPLE_CSV)
    (settings.statements_dir / "dompet" / "2026").mkdir(parents=True)
    write_text(settings.statements_dir / "dompet" / "2026" / "ekspor.csv", OVERLAP_CSV)
    watcher.start()
    assert _wait_for(lambda: _imports(factory) == 2 and not _statement_files_left(settings))
    assert _transactions(factory) > 0
    # The guide is written once and never imported.
    assert (settings.statements_dir / STATEMENTS_NOTE_NAME).is_file()


def test_a_statement_dropped_in_a_subfolder_while_running_is_imported(
    watcher: InboxWatcher, settings: Settings, factory: sessionmaker[Session]
) -> None:
    watcher.start()
    (settings.statements_dir / "bank").mkdir()
    write_text(settings.statements_dir / "bank" / "mutasi.csv", SIMPLE_CSV)
    assert _wait_for(lambda: _imports(factory) == 1 and not _statement_files_left(settings))
    assert _transactions(factory) > 0


def test_a_subfolder_named_like_an_account_puts_the_rows_in_that_account(
    watcher: InboxWatcher, settings: Settings, factory: sessionmaker[Session]
) -> None:
    account_id = _account(factory, "Rekening Gaji")
    folder = settings.statements_dir / "rekening  GAJI"
    folder.mkdir()
    write_text(folder / "mutasi.csv", SIMPLE_CSV)
    watcher.start()
    assert _wait_for(lambda: _imports(factory) == 1 and not _statement_files_left(settings))
    ids = _account_ids(factory)
    assert ids and set(ids) == {account_id}


def test_a_subfolder_that_names_no_account_and_the_folder_itself_use_no_account(
    settings: Settings, factory: sessionmaker[Session]
) -> None:
    settings.ensure_data_dirs()
    wanted = _account(factory, "Dompet")
    _account(factory, "Kembar")
    _account(factory, "kembar")
    root = settings.statements_dir
    with factory() as session:
        assert statement_account_id(session, settings, root / "Dompet" / "a.csv") == wanted
        assert statement_account_id(session, settings, root / "dompet" / "x" / "a.csv") == wanted
        assert statement_account_id(session, settings, root / "a.csv") is None
        assert statement_account_id(session, settings, root / "Lain" / "a.csv") is None
        # Two accounts share the name: nothing is guessed.
        assert statement_account_id(session, settings, root / "Kembar" / "a.csv") is None
        assert statement_account_id(session, settings, settings.inbox_dir / "a.csv") is None


def test_a_file_dropped_in_a_hidden_subfolder_while_running_is_left_alone(
    watcher: InboxWatcher, settings: Settings, factory: sessionmaker[Session]
) -> None:
    watcher.start()
    (settings.statements_dir / ".arsip").mkdir()
    hidden = settings.statements_dir / ".arsip" / "lama.csv"
    write_text(hidden, OVERLAP_CSV)
    write_text(settings.statements_dir / "baru.csv", SIMPLE_CSV)
    assert _wait_for(lambda: _imports(factory) == 1 and _statement_files_left(settings) == [hidden])
    time.sleep(0.5)
    assert _imports(factory) == 1 and hidden.is_file()


def test_hidden_folders_and_the_guide_are_left_alone(settings: Settings) -> None:
    settings.ensure_data_dirs()
    root = settings.statements_dir
    ensure_statements_note(settings)
    (root / ".arsip").mkdir()
    write_text(root / ".arsip" / "lama.csv", SIMPLE_CSV)
    write_text(root / "unduhan.csv.part", SIMPLE_CSV)
    write_text(root / "baru.csv", SIMPLE_CSV)
    assert statement_files(settings) == [root / "baru.csv"]
    # A guide the user changed is kept.
    (root / STATEMENTS_NOTE_NAME).write_text("catatanku", encoding="utf-8")
    ensure_statements_note(settings)
    assert (root / STATEMENTS_NOTE_NAME).read_text(encoding="utf-8") == "catatanku"
