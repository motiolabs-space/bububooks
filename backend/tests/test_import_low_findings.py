"""Import pipeline: the LOW findings of the Phase 2 review (P2-L1 to P2-L12)."""

import json
import os
import threading
import time
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from bububook.core.db import make_session_factory
from bububook.core.settings import Settings
from bububook.models import Account, ImportFile, Setting, Transaction
from bububook.models.enums import AccountType, ImportStatus
from bububook.parsers import pdf_text, values
from bububook.parsers.base import ParseError
from bububook.parsers.generic_csv import (
    CONFIDENT,
    ColumnMapping,
    detect_columns,
    find_header_row,
    parse_grid,
    read_csv_grid,
)
from bububook.parsers.values import parse_date
from bububook.services import accounts as account_service
from bububook.services import imports as service
from bububook.services.watcher import InboxWatcher
from tests.import_fixtures import PDF_LINES, SIMPLE_CSV, UNSIGNED_CSV, write_pdf, write_text

# --- P2-L1: two-digit years ---------------------------------------------------------------


@pytest.fixture
def year_2026(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(values, "_this_year", lambda: 2026)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("05-Jan-99", date(1999, 1, 5)),
        ("05/01/99", date(1999, 1, 5)),
        ("31/12/28", date(1928, 12, 31)),
        ("05/01/26", date(2026, 1, 5)),
        ("05 Jan 25", date(2025, 1, 5)),
        # One year ahead is still this century: a due date after New Year.
        ("05/01/27", date(2027, 1, 5)),
        ("05/01/00", date(2000, 1, 5)),
        # Four digits are taken as written.
        ("05/01/2099", date(2099, 1, 5)),
        ("2099-01-05", date(2099, 1, 5)),
    ],
)
def test_a_two_digit_year_far_ahead_is_last_century(
    year_2026: None, text: str, expected: date
) -> None:
    assert parse_date(text) == expected


def test_the_pivot_follows_the_clock() -> None:
    this_year = date.today().year
    assert parse_date(f"05/01/{this_year % 100:02d}") == date(this_year, 1, 5)
    far = (this_year + 2) % 100
    assert parse_date(f"05/01/{far:02d}") == date(this_year + 2 - 100, 1, 5)


# --- P2-L2: a date column that proves both orders -----------------------------------------

MIXED_ORDER_CSV = (
    "Tanggal,Keterangan,Jumlah\n"
    "13/02/2026,Kopi Contoh,-25000\n"
    "14/02/2026,Parkir Contoh,-5000\n"
    "02/15/2026,Belanja Contoh,-150000\n"
    "02/16/2026,Gaji Contoh,5000000\n"
)


def test_a_date_column_that_proves_both_orders_is_not_trusted(tmp_path: Path) -> None:
    grid = read_csv_grid(write_text(tmp_path / "campur.csv", MIXED_ORDER_CSV))
    detection = detect_columns(grid)
    assert detection.mapping is not None
    assert detection.confidence < CONFIDENT


def test_one_order_only_is_still_trusted(tmp_path: Path) -> None:
    day_first = MIXED_ORDER_CSV.replace("02/15/2026", "15/02/2026").replace(
        "02/16/2026", "16/02/2026"
    )
    grid = read_csv_grid(write_text(tmp_path / "hari.csv", day_first))
    assert detect_columns(grid).confidence >= CONFIDENT


def test_a_mixed_file_waits_for_the_user_instead_of_losing_rows(
    session: Session, settings: Settings
) -> None:
    path = write_text(settings.inbox_dir / "campur.csv", MIXED_ORDER_CSV)
    outcome = service.import_path(session, settings, path)
    assert outcome.import_file.status == ImportStatus.PENDING
    assert session.scalar(select(func.count()).select_from(Transaction)) == 0


# --- P2-L3: a data row that reads like a header -------------------------------------------


def test_a_data_row_with_two_role_words_is_not_taken_as_the_header(tmp_path: Path) -> None:
    text = (
        "01/02/2026,debit,25000,CR\n"
        "02/02/2026,Kopi Contoh,15000,DB\n"
        "03/02/2026,Parkir Contoh,5000,DB\n"
    )
    grid = read_csv_grid(write_text(tmp_path / "tanpa-judul.csv", text))
    assert find_header_row(grid) is None
    detection = detect_columns(grid)
    assert detection.mapping is not None
    assert detection.mapping.header_row is None
    parsed = parse_grid(grid, detection.mapping)
    # The first row is a transaction like the others.
    assert [item.amount for item in parsed.transactions] == [25_000, -15_000, -5_000]


def test_a_real_header_is_still_found_below_a_preamble(tmp_path: Path) -> None:
    text = (
        "Laporan Contoh,,\n"
        "Periode,01/02/2026,\n"
        "Tanggal,Keterangan,Jumlah\n"
        "01/02/2026,Kopi Contoh,-25000\n"
    )
    grid = read_csv_grid(write_text(tmp_path / "judul.csv", text))
    assert find_header_row(grid) == 2
    assert find_header_row(read_csv_grid(write_text(tmp_path / "biasa.csv", SIMPLE_CSV))) == 0


# --- P2-L12: direction column and negate_amount -------------------------------------------


def test_negate_amount_does_not_turn_a_sign_the_direction_column_gave(tmp_path: Path) -> None:
    text = (
        "Tanggal,Keterangan,Jumlah,Jenis\n"
        "01/02/2026,Gaji Contoh,5000000,CR\n"
        "02/02/2026,Kopi Contoh,25000,DB\n"
        "03/02/2026,Tanpa Tanda,7000,\n"
    )
    grid = read_csv_grid(write_text(tmp_path / "arah.csv", text))
    mapping = ColumnMapping(
        header_row=0,
        date_column=0,
        description_column=1,
        amount_column=2,
        direction_column=3,
        negate_amount=True,
    )
    amounts = [item.amount for item in parse_grid(grid, mapping).transactions]
    # CR stays money in and DB money out; only the row without a mark is turned.
    assert amounts == [5_000_000, -25_000, -7_000]


# --- P2-L10: a PDF longer than the page limit ----------------------------------------------


def test_a_pdf_with_more_pages_than_the_limit_is_refused_with_a_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write_pdf(tmp_path / "laporan.pdf", PDF_LINES)
    assert pdf_text.extract_pdf_text(path)
    monkeypatch.setattr(pdf_text, "MAX_PAGES", 0)
    with pytest.raises(ParseError) as excinfo:
        pdf_text.extract_pdf_text(path)
    assert "lebih dari 0 halaman" in excinfo.value.message
    # A look at the first page (to find a plugin) never fails for the length.
    assert pdf_text.extract_pdf_text(path, max_pages=1)


def test_a_too_long_pdf_fails_the_import_with_that_message(
    session: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pdf_text, "MAX_PAGES", 0)
    path = write_pdf(settings.inbox_dir / "laporan.pdf", PDF_LINES)
    record = service.import_path(session, settings, path).import_file
    assert record.status == ImportStatus.FAILED
    assert record.error is not None and "halaman" in record.error


# --- P2-L8: file names ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "stored", "shown"),
    [
        ("a.csv.", "a.csv", "a.csv"),
        ("a.csv. . ", "a.csv", "a.csv"),
        ("mutasi. ", "mutasi", "mutasi"),
        ("mutasi januari é.csv", "mutasi januari _.csv", "mutasi januari é.csv"),
        ("明細書.xlsx", "_.xlsx", "明細書.xlsx"),
        ("../../rahasia/laporan<1>.pdf", "laporan_1_.pdf", "laporan_1_.pdf"),
        ("laporan\x00\n.csv", "laporan_.csv", "laporan_.csv"),
        ("...", "berkas", "berkas"),
    ],
)
def test_stored_names_are_plain_and_shown_names_keep_their_letters(
    name: str, stored: str, shown: str
) -> None:
    assert service.safe_filename(name) == stored
    assert service.display_filename(name) == shown


def test_the_history_shows_the_letters_and_the_disk_gets_ascii(
    session: Session, settings: Settings
) -> None:
    staged = service.stage_copy(settings, write_text(settings.data_dir / "x.csv", SIMPLE_CSV))
    record = service.import_path(
        session, settings, staged, original_name="Mutasi Février 明細.csv."
    ).import_file
    assert record.status == ImportStatus.PROCESSED
    assert record.filename == "Mutasi Février 明細.csv"
    assert record.stored_name is not None
    assert record.stored_name.isascii()
    assert record.stored_name.endswith(".csv")
    assert (settings.processed_dir / record.stored_name).is_file()


# --- P2-L7: a deleted account and the remembered mappings ----------------------------------


def _remembered_account(session: Session) -> list[int | None]:
    rows = session.scalars(
        select(Setting).where(Setting.key.startswith(service.MAPPING_SETTING_PREFIX))
    ).all()
    return [json.loads(row.value)["account_id"] for row in rows]


def test_deleting_an_account_takes_it_out_of_the_remembered_mappings(
    seeded: Session, settings: Settings
) -> None:
    session = seeded
    kept = Account(name="Tetap", type=AccountType.BANK)
    gone = Account(name="Dihapus", type=AccountType.BANK)
    session.add_all([kept, gone])
    session.commit()
    mapping = ColumnMapping(header_row=0, date_column=0, description_column=1, amount_column=2)
    service._remember(session, "tanda-a", mapping, gone.id)
    service._remember(session, "tanda-b", mapping, kept.id)
    session.add(Setting(key=service.MAPPING_SETTING_PREFIX + "rusak", value="bukan json"))
    session.commit()
    gone_id = gone.id

    account_service.delete_account(session, gone_id)

    assert service._load_remembered(session, "tanda-a") == (mapping, None)
    assert service._load_remembered(session, "tanda-b") == (mapping, kept.id)
    # Whoever gets the freed id next does not inherit the mapping.
    reborn = Account(id=gone_id, name="Baru", type=AccountType.CASH)
    session.add(reborn)
    session.commit()
    assert service._load_remembered(session, "tanda-a") == (mapping, None)


def test_a_new_account_does_not_inherit_the_files_of_a_deleted_one(client: TestClient) -> None:
    first = client.post("/api/accounts", json={"name": "Lama", "type": "bank"}).json()
    upload = client.post(
        "/api/imports",
        files={"file": ("a.csv", UNSIGNED_CSV.encode())},
        data={"account_id": str(first["id"])},
    ).json()
    import_id = upload["id"]
    preview = client.get(f"/api/imports/{import_id}/preview").json()
    confirmed = client.post(
        f"/api/imports/{import_id}/mapping",
        json={"mapping": {**preview["mapping"], "negate_amount": True}, "remember": True},
    )
    assert confirmed.status_code == 200, confirmed.text
    factory = make_session_factory(client.app.state.engine)  # type: ignore[attr-defined]
    with factory() as session:
        assert _remembered_account(session) == [first["id"]]
        # The account can only go once its rows are gone.
        for row in session.scalars(select(Transaction)).all():
            session.delete(row)
        session.commit()
    assert client.delete(f"/api/accounts/{first['id']}").status_code == 204
    with factory() as session:
        assert _remembered_account(session) == [None]


# --- P2-L11: paging of the history ---------------------------------------------------------


def test_the_import_history_can_be_paged(client: TestClient) -> None:
    factory = make_session_factory(client.app.state.engine)  # type: ignore[attr-defined]
    with factory() as session:
        for number in range(205):
            session.add(
                ImportFile(
                    filename=f"berkas-{number:03d}.csv",
                    sha256=f"{number:064d}",
                    source_type="generic_csv",
                    status=ImportStatus.PROCESSED,
                )
            )
        session.commit()
    default = client.get("/api/imports").json()
    assert len(default) == 200
    assert default[0]["filename"] == "berkas-204.csv"
    rest = client.get("/api/imports", params={"offset": 200}).json()
    assert [item["filename"] for item in rest] == [f"berkas-{n:03d}.csv" for n in (4, 3, 2, 1, 0)]
    page = client.get("/api/imports", params={"limit": 2, "offset": 1}).json()
    assert [item["filename"] for item in page] == ["berkas-203.csv", "berkas-202.csv"]
    assert len(client.get("/api/imports", params={"limit": 500}).json()) == 205
    for bad in ({"limit": 0}, {"limit": 501}, {"offset": -1}, {"offset": 10**12}, {"limit": "x"}):
        assert client.get("/api/imports", params=bad).status_code == 422, bad


# --- P2-L6: a waiting file that could not be kept ------------------------------------------


def test_a_waiting_import_whose_file_cannot_be_kept_fails_with_a_message(
    session: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write_text(settings.inbox_dir / "tanpa-tanda.csv", UNSIGNED_CSV)

    def refuse(source: Path, target: Path) -> None:
        raise PermissionError("no")

    monkeypatch.setattr(service, "_move", refuse)
    record = service.import_path(session, settings, path).import_file
    # Not `pending`: it could never be previewed without its file in pending/.
    assert record.status == ImportStatus.FAILED
    assert record.error == service.MSG_NOT_KEPT
    assert path.is_file()

    # Once the folder works again the same file is simply imported again.
    monkeypatch.undo()
    again = service.import_path(session, settings, path)
    assert again.duplicate is False
    assert again.import_file.id == record.id
    assert again.import_file.status == ImportStatus.PENDING
    assert service.preview_import(session, settings, record.id).columns


# --- P2-L5: two processes -----------------------------------------------------------------


def test_clean_staging_leaves_a_copy_that_another_process_just_made(settings: Settings) -> None:
    settings.ensure_data_dirs()
    fresh = service.staging_path(settings, "baru.csv")
    fresh.write_text("x", encoding="utf-8")
    old = service.staging_path(settings, "lama.csv")
    old.write_text("x", encoding="utf-8")
    two_minutes_ago = time.time() - 120
    os.utime(old, (two_minutes_ago, two_minutes_ago))
    service.clean_staging(settings)
    assert fresh.exists()
    assert not old.exists()
    # A minute later the first one is a leftover too.
    service.clean_staging(settings, now=time.time() + 61)
    assert not fresh.exists()


def test_the_command_line_reports_a_file_it_cannot_read_without_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from typer.testing import CliRunner

    from bububook.cli import app
    from bububook.core.settings import get_settings

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BUBU_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("BUBU_AI_PROVIDER", "none")
    get_settings.cache_clear()
    try:
        write_text(tmp_path / "data" / "inbox" / "a.csv", SIMPLE_CSV)
        write_text(tmp_path / "data" / "inbox" / "b.csv", SIMPLE_CSV.replace("Kopi", "Teh"))
        real = service.sha256_of

        def taken_by_the_other_process(path: Path) -> str:
            if path.name == "a.csv":
                raise PermissionError("held by another process")
            return real(path)

        monkeypatch.setattr(service, "sha256_of", taken_by_the_other_process)
        result = CliRunner().invoke(app, ["import"])
    finally:
        get_settings.cache_clear()
    assert result.exit_code == 1
    assert result.exception is None or isinstance(result.exception, SystemExit)
    assert "[!!] a.csv: berkas tidak bisa dibaca saat ini (PermissionError)" in result.output
    # The other file is still imported.
    assert "[OK] b.csv: 4 transaksi baru" in result.output
    assert "Traceback" not in result.output


# --- P2-L4: a file that is not ready in time -----------------------------------------------


def _count(engine: Engine) -> int:
    with make_session_factory(engine)() as session:
        return session.scalar(select(func.count()).select_from(Transaction)) or 0


def _wait_for(condition: object, seconds: float = 20.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():  # type: ignore[operator]
            return True
        time.sleep(0.05)
    return bool(condition())  # type: ignore[operator]


def test_a_file_that_is_written_slowly_is_imported_once_it_is_done(
    settings: Settings, engine: Engine
) -> None:
    """Longer than one wait: the file used to be dropped and stayed in the inbox."""
    settings.ensure_data_dirs()
    watcher = InboxWatcher(
        settings, make_session_factory(engine), settle_seconds=0.05, settle_timeout=0.3
    )
    path = settings.inbox_dir / "lambat.csv"
    lines = SIMPLE_CSV.splitlines(keepends=True)
    path.write_text(lines[0], encoding="utf-8")
    done = threading.Event()

    def write_slowly() -> None:
        # Grows every 20 ms for about 1.2 seconds: four waits of 0.3 seconds pass.
        with path.open("a", encoding="utf-8") as handle:
            for _ in range(60):
                handle.write(" ")
                handle.flush()
                time.sleep(0.02)
            handle.write("\n" + "".join(lines[1:]))
        done.set()

    writer = threading.Thread(target=write_slowly, daemon=True)
    try:
        watcher.start()
        writer.start()
        assert _wait_for(lambda: _count(engine) == 4)
        assert done.is_set()
        assert _wait_for(lambda: not path.exists())
    finally:
        writer.join(timeout=10)
        watcher.stop(timeout=5)


def test_a_file_that_never_settles_is_given_up_after_a_bounded_number_of_waits(
    settings: Settings, engine: Engine
) -> None:
    settings.ensure_data_dirs()
    watcher = InboxWatcher(
        settings,
        make_session_factory(engine),
        settle_seconds=0.02,
        settle_timeout=0.1,
        max_settle_tries=3,
    )
    path = settings.inbox_dir / "tumbuh.csv"
    path.write_text("x", encoding="utf-8")
    stop = threading.Event()

    def grow() -> None:
        with path.open("a", encoding="utf-8") as handle:
            while not stop.is_set():
                handle.write("x")
                handle.flush()
                time.sleep(0.005)

    writer = threading.Thread(target=grow, daemon=True)
    writer.start()
    try:
        watcher.start()
        assert _wait_for(lambda: path in watcher._waiting)
        # Three waits of 0.1 seconds, then the file is let go and the queue is free.
        assert _wait_for(lambda: path not in watcher._waiting and not watcher._tries)
        assert watcher.running
        assert path.exists()
        assert _count(engine) == 0
    finally:
        stop.set()
        writer.join(timeout=10)
        watcher.stop(timeout=5)
