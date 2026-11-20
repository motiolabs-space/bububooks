"""Import pipeline: dedup, parser choice, pending mappings, and file moves.

Every file is synthetic and written to tmp_path. Nothing touches data/ or samples/.
"""

import logging
import time
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from bububook.ai.base import AIError
from bububook.ai.none_provider import NoneProvider
from bububook.core.settings import Settings
from bububook.models import Account, ImportFile, Setting, Transaction
from bububook.models.enums import AccountType, ImportStatus, TransactionType
from bububook.parsers.base import RawTransaction
from bububook.parsers.generic_csv import ColumnMapping
from bububook.services import imports as service
from bububook.services.errors import ConflictError, InvalidInputError, NotFoundError
from tests.import_fixtures import (
    DEBIT_CREDIT_CSV,
    GOOD_EXTRACTOR_ANSWER,
    HEADERLESS_CSV,
    OVERLAP_CSV,
    PDF_LINES,
    SIMPLE_CSV,
    SIMPLE_XLSX_ROWS,
    UNSIGNED_CSV,
    FakeExtractor,
    FakePlugin,
    write_pdf,
    write_text,
    write_xlsx,
)


def _count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Transaction)) or 0


def _inbox(settings: Settings, name: str, text: str) -> Path:
    settings.ensure_data_dirs()
    return write_text(settings.inbox_dir / name, text)


def _account(session: Session, name: str = "Akun Contoh") -> Account:
    account = Account(name=name, type=AccountType.BANK)
    session.add(account)
    session.commit()
    return account


def _names(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


# --- acceptance: the same fixture twice adds zero rows -----------------------------------


def test_importing_the_same_file_twice_adds_zero_rows(session: Session, settings: Settings) -> None:
    first = service.import_path(session, settings, _inbox(settings, "mutasi.csv", SIMPLE_CSV))
    assert first.duplicate is False
    assert first.import_file.status == ImportStatus.PROCESSED
    assert first.import_file.row_count == 4
    assert first.import_file.duplicate_count == 0
    assert _count(session) == 4

    second = service.import_path(session, settings, _inbox(settings, "mutasi.csv", SIMPLE_CSV))
    assert second.duplicate is True
    assert second.import_file.id == first.import_file.id
    assert _count(session) == 4
    assert session.scalar(select(func.count()).select_from(ImportFile)) == 1


def test_same_rows_in_a_different_file_add_zero_rows(session: Session, settings: Settings) -> None:
    # Same transactions, different bytes (another line ending): the file hash does not
    # match, so the row hashes have to catch it.
    service.import_path(session, settings, _inbox(settings, "a.csv", SIMPLE_CSV))
    again = service.import_path(
        session, settings, _inbox(settings, "b.csv", SIMPLE_CSV.replace("\n", "\r\n"))
    )
    assert again.duplicate is False
    assert again.import_file.status == ImportStatus.PROCESSED
    assert again.import_file.row_count == 0
    assert again.import_file.duplicate_count == 4
    assert _count(session) == 4


def test_overlapping_periods_only_add_the_new_rows(session: Session, settings: Settings) -> None:
    service.import_path(session, settings, _inbox(settings, "februari-1.csv", SIMPLE_CSV))
    outcome = service.import_path(
        session, settings, _inbox(settings, "februari-2.csv", OVERLAP_CSV)
    )
    assert outcome.import_file.row_count == 2
    assert outcome.import_file.duplicate_count == 2
    assert _count(session) == 6


def test_csv_and_xlsx_of_the_same_rows_match(session: Session, settings: Settings) -> None:
    service.import_path(session, settings, _inbox(settings, "mutasi.csv", SIMPLE_CSV))
    settings.ensure_data_dirs()
    outcome = service.import_path(
        session, settings, write_xlsx(settings.inbox_dir / "mutasi.xlsx", SIMPLE_XLSX_ROWS)
    )
    assert outcome.import_file.source_type == "generic_xlsx"
    assert outcome.import_file.row_count == 0
    assert outcome.import_file.duplicate_count == 3


def test_identical_rows_inside_one_file_are_all_kept(session: Session, settings: Settings) -> None:
    text = (
        "Tanggal,Keterangan,Jumlah\n"
        "02/02/2026,Kopi Contoh,-25000\n"
        "02/02/2026,Kopi Contoh,-25000\n"
        "02/02/2026,kopi   contoh,-25000\n"
    )
    outcome = service.import_path(session, settings, _inbox(settings, "kopi.csv", text))
    assert outcome.import_file.row_count == 3
    # The same three rows again, in a longer file: still nothing new for them.
    longer = text + "03/02/2026,Roti Contoh,-10000\n"
    again = service.import_path(session, settings, _inbox(settings, "kopi-2.csv", longer))
    assert again.import_file.row_count == 1
    assert again.import_file.duplicate_count == 3


def test_dedup_hash_follows_the_spec_formula() -> None:
    first = service.compute_dedup_hash(7, date(2026, 2, 2), -25000, "  Kopi   CONTOH ")
    assert first == service.compute_dedup_hash(7, date(2026, 2, 2), -25000, "kopi contoh")
    assert len(first) == 64
    assert first != service.compute_dedup_hash(8, date(2026, 2, 2), -25000, "kopi contoh")
    assert first != service.compute_dedup_hash(7, date(2026, 2, 3), -25000, "kopi contoh")
    assert first != service.compute_dedup_hash(7, date(2026, 2, 2), 25000, "kopi contoh")
    assert first != service.compute_dedup_hash(7, date(2026, 2, 2), -25000, "kopi contoh", 1)
    rows = [RawTransaction(date(2026, 2, 2), -25000, "Kopi Contoh")] * 2
    assert len(set(service.dedup_hashes(rows, None))) == 2


# --- what gets stored ---------------------------------------------------------------------


def test_rows_are_stored_as_signed_rupiah_with_a_type(session: Session, settings: Settings) -> None:
    account = _account(session)
    outcome = service.import_path(
        session, settings, _inbox(settings, "mutasi.csv", SIMPLE_CSV), account_id=account.id
    )
    rows = session.scalars(select(Transaction).order_by(Transaction.date)).all()
    assert [(row.date, row.amount, row.type, row.description) for row in rows] == [
        (date(2026, 2, 1), 5_000_000, TransactionType.PEMASUKAN, "Gaji Contoh"),
        (date(2026, 2, 2), -25_000, TransactionType.PENGELUARAN, "Kopi Contoh"),
        (date(2026, 2, 3), -150_000, TransactionType.PENGELUARAN, "Belanja Contoh"),
        (date(2026, 2, 4), -5_000, TransactionType.PENGELUARAN, "Parkir Contoh"),
    ]
    assert {row.account_id for row in rows} == {account.id}
    assert {row.import_file_id for row in rows} == {outcome.import_file.id}
    # Categorization is a later step: nothing is guessed here.
    assert {row.category_id for row in rows} == {None}
    assert {row.categorized_by for row in rows} == {None}
    assert outcome.import_file.account_id == account.id
    assert outcome.import_file.source_type == "generic_csv"


def test_unknown_account_is_refused_before_anything_happens(
    session: Session, settings: Settings
) -> None:
    path = _inbox(settings, "mutasi.csv", SIMPLE_CSV)
    with pytest.raises(NotFoundError):
        service.import_path(session, settings, path, account_id=999)
    assert path.is_file()
    assert session.scalar(select(func.count()).select_from(ImportFile)) == 0


def test_missing_file(session: Session, settings: Settings) -> None:
    with pytest.raises(NotFoundError):
        service.import_path(session, settings, settings.inbox_dir / "tidak-ada.csv")


# --- file moves ---------------------------------------------------------------------------


def test_files_move_to_processed_failed_and_pending(session: Session, settings: Settings) -> None:
    good = service.import_path(session, settings, _inbox(settings, "baik.csv", SIMPLE_CSV))
    bad = service.import_path(session, settings, _inbox(settings, "catatan.json", "{}"))
    waiting = service.import_path(session, settings, _inbox(settings, "ragu.csv", UNSIGNED_CSV))

    assert _names(settings.inbox_dir) == []
    assert _names(settings.processed_dir) == [good.import_file.stored_name]
    assert _names(settings.failed_dir) == [bad.import_file.stored_name]
    assert _names(settings.pending_dir) == [waiting.import_file.stored_name]
    assert good.import_file.stored_name is not None
    assert good.import_file.stored_name.endswith("_baik.csv")
    assert (settings.processed_dir / good.import_file.stored_name).read_text(
        encoding="utf-8"
    ) == SIMPLE_CSV

    assert bad.import_file.status == ImportStatus.FAILED
    assert bad.import_file.error == service.MSG_UNSUPPORTED
    assert bad.import_file.row_count == 0
    assert waiting.import_file.status == ImportStatus.PENDING


def test_a_repeated_file_leaves_the_inbox_too(session: Session, settings: Settings) -> None:
    service.import_path(session, settings, _inbox(settings, "mutasi.csv", SIMPLE_CSV))
    service.import_path(session, settings, _inbox(settings, "salinan.csv", SIMPLE_CSV))
    assert _names(settings.inbox_dir) == []
    assert len(_names(settings.processed_dir)) == 1


def test_stage_copy_keeps_the_users_own_file(
    session: Session, settings: Settings, tmp_path: Path
) -> None:
    original = write_text(tmp_path / "milik pengguna" / "mutasi.csv", SIMPLE_CSV)
    staged = service.stage_copy(settings, original)
    outcome = service.import_path(session, settings, staged, original_name=original.name)
    assert original.read_text(encoding="utf-8") == SIMPLE_CSV
    assert not staged.exists()
    assert outcome.import_file.filename == "mutasi.csv"


def test_clean_staging_removes_leftovers_only(settings: Settings) -> None:
    settings.ensure_data_dirs()
    leftover = service.staging_path(settings, "x.csv")
    leftover.write_text("x", encoding="utf-8")
    kept = write_text(settings.pending_dir / "abc_menunggu.csv", "x")
    # A leftover is a copy older than a minute; a younger one may be in use (P2-L5).
    service.clean_staging(settings, now=time.time() + 120)
    assert not leftover.exists()
    assert kept.exists()


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("mutasi.csv", "mutasi.csv"),
        ("../../etc/rahasia.csv", "rahasia.csv"),
        ("C:\\Users\\orang\\mutasi feb.XLSX", "mutasi feb.XLSX"),
        ("laporan<>:|?*.pdf", "laporan_.pdf"),
        ("", "berkas"),
        ("...", "berkas"),
    ],
)
def test_safe_filename(name: str, expected: str) -> None:
    assert service.safe_filename(name) == expected


# --- failures -----------------------------------------------------------------------------


def test_a_failed_import_can_be_tried_again(session: Session, settings: Settings) -> None:
    write_pdf(settings.inbox_dir / "laporan.pdf", PDF_LINES)
    failed = service.import_path(session, settings, settings.inbox_dir / "laporan.pdf")
    assert failed.import_file.status == ImportStatus.FAILED
    assert len(_names(settings.failed_dir)) == 1

    write_pdf(settings.inbox_dir / "laporan.pdf", PDF_LINES)
    retried = service.import_path(
        session,
        settings,
        settings.inbox_dir / "laporan.pdf",
        ai=FakeExtractor(GOOD_EXTRACTOR_ANSWER),
    )
    assert retried.duplicate is False
    assert retried.import_file.id == failed.import_file.id
    assert retried.import_file.status == ImportStatus.PROCESSED
    assert retried.import_file.error is None
    assert _names(settings.failed_dir) == []
    assert len(_names(settings.processed_dir)) == 1


def test_empty_and_unreadable_tables_fail_with_a_message(
    session: Session, settings: Settings
) -> None:
    empty = service.import_path(session, settings, _inbox(settings, "kosong.csv", "\n\n"))
    assert empty.import_file.status == ImportStatus.FAILED
    assert empty.import_file.error == service.MSG_EMPTY

    settings.inbox_dir.joinpath("rusak.xlsx").write_bytes(b"not a workbook")
    broken = service.import_path(session, settings, settings.inbox_dir / "rusak.xlsx")
    assert broken.import_file.status == ImportStatus.FAILED
    assert "Excel" in (broken.import_file.error or "")
    assert broken.import_file.source_type == "generic_xlsx"
    assert _count(session) == 0


def test_unexpected_error_never_leaks_contents(
    session: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def explode(path: Path) -> None:
        raise RuntimeError("RAHASIA Kopi Contoh -25000")

    monkeypatch.setattr(service, "read_grid", explode)
    with caplog.at_level(logging.DEBUG, logger="bububook"):
        outcome = service.import_path(session, settings, _inbox(settings, "mutasi.csv", SIMPLE_CSV))
    assert outcome.import_file.status == ImportStatus.FAILED
    assert outcome.import_file.error == service.MSG_UNEXPECTED.format(kind="RuntimeError")
    assert "RAHASIA" not in caplog.text
    assert _names(settings.inbox_dir) == []
    assert len(_names(settings.failed_dir)) == 1
    assert _count(session) == 0


def test_logs_never_contain_statement_contents(
    session: Session, settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG, logger="bububook"):
        service.import_path(session, settings, _inbox(settings, "mutasi-rahasia.csv", SIMPLE_CSV))
        service.import_path(session, settings, _inbox(settings, "ragu.csv", UNSIGNED_CSV))
        service.import_path(session, settings, _inbox(settings, "catatan.json", "{}"))
    assert "processed, 4 new, 0 duplicate" in caplog.text
    for secret in ("Kopi", "Gaji", "Contoh", "25000", "5000000", "mutasi-rahasia"):
        assert secret not in caplog.text


# --- pending mapping ----------------------------------------------------------------------


def test_low_confidence_waits_for_the_user(session: Session, settings: Settings) -> None:
    outcome = service.import_path(session, settings, _inbox(settings, "ragu.csv", UNSIGNED_CSV))
    record = outcome.import_file
    assert record.status == ImportStatus.PENDING
    assert record.row_count == 0
    assert _count(session) == 0
    assert record.mapping is not None
    assert record.mapping["confidence"] < 0.8
    assert record.mapping["mapping"]["amount_column"] == 2

    preview = service.preview_import(session, settings, record.id)
    assert preview.columns == ["Tanggal", "Keterangan", "Jumlah"]
    assert preview.rows[0] == ["01/02/2026", "Kopi Contoh", "25000"]
    assert preview.mapping is not None
    assert preview.confidence < 0.8


def test_confirming_the_mapping_imports_and_moves_the_file(
    session: Session, settings: Settings
) -> None:
    account = _account(session)
    record = service.import_path(
        session, settings, _inbox(settings, "ragu.csv", UNSIGNED_CSV)
    ).import_file
    mapping = ColumnMapping(
        header_row=0, date_column=0, description_column=1, amount_column=2, negate_amount=True
    )
    done = service.confirm_mapping(session, settings, record.id, mapping, account_id=account.id)
    assert done.status == ImportStatus.PROCESSED
    assert done.row_count == 2
    assert done.account_id == account.id
    assert _names(settings.pending_dir) == []
    assert _names(settings.processed_dir) == [done.stored_name]
    amounts = session.scalars(select(Transaction.amount).order_by(Transaction.date)).all()
    assert list(amounts) == [-25_000, -150_000]

    with pytest.raises(ConflictError):
        service.confirm_mapping(session, settings, record.id, mapping)
    with pytest.raises(ConflictError):
        service.preview_import(session, settings, record.id)


def test_a_confirmed_mapping_is_remembered_for_the_same_header(
    session: Session, settings: Settings
) -> None:
    account = _account(session)
    record = service.import_path(
        session, settings, _inbox(settings, "ragu.csv", UNSIGNED_CSV)
    ).import_file
    mapping = ColumnMapping(
        header_row=0, date_column=0, description_column=1, amount_column=2, negate_amount=True
    )
    service.confirm_mapping(session, settings, record.id, mapping, account_id=account.id)
    assert session.scalar(select(func.count()).select_from(Setting)) == 1

    # Next month's file from the same source: no question, same columns, same account,
    # and the row that overlaps is not added again.
    next_file = (
        "Tanggal,Keterangan,Jumlah\n"
        "02/02/2026,Belanja Contoh,150000\n"
        "09/02/2026,Roti Contoh,10000\n"
    )
    outcome = service.import_path(session, settings, _inbox(settings, "ragu-2.csv", next_file))
    assert outcome.import_file.status == ImportStatus.PROCESSED
    assert outcome.import_file.account_id == account.id
    assert outcome.import_file.row_count == 1
    assert outcome.import_file.duplicate_count == 1
    newest = session.scalars(select(Transaction).order_by(Transaction.id.desc())).first()
    assert newest is not None
    assert (newest.amount, newest.account_id) == (-10_000, account.id)


def test_remember_can_be_switched_off(session: Session, settings: Settings) -> None:
    record = service.import_path(
        session, settings, _inbox(settings, "ragu.csv", UNSIGNED_CSV)
    ).import_file
    mapping = ColumnMapping(header_row=0, date_column=0, description_column=1, amount_column=2)
    service.confirm_mapping(session, settings, record.id, mapping, remember=False)
    assert session.scalar(select(func.count()).select_from(Setting)) == 0
    again = service.import_path(
        session,
        settings,
        _inbox(settings, "ragu-2.csv", UNSIGNED_CSV.replace("Kopi", "Teh")),
    )
    assert again.import_file.status == ImportStatus.PENDING


def test_a_remembered_mapping_that_no_longer_fits_is_not_used(
    session: Session, settings: Settings
) -> None:
    record = service.import_path(
        session, settings, _inbox(settings, "ragu.csv", UNSIGNED_CSV)
    ).import_file
    # The user picks a wrong but workable mapping for this file...
    mapping = ColumnMapping(header_row=0, date_column=0, description_column=1, amount_column=2)
    service.confirm_mapping(session, settings, record.id, mapping)
    # ...and a later file with the same header has text where the amounts were.
    odd = (
        "Tanggal,Keterangan,Jumlah\n01/02/2026,Kopi Contoh,dua puluh\n02/02/2026,Teh Contoh,lima\n"
    )
    outcome = service.import_path(session, settings, _inbox(settings, "aneh.csv", odd))
    assert outcome.import_file.status == ImportStatus.PENDING
    assert _count(session) == 2


def test_confirm_mapping_rejects_bad_choices(session: Session, settings: Settings) -> None:
    record = service.import_path(
        session, settings, _inbox(settings, "tanpa-kepala.csv", HEADERLESS_CSV)
    ).import_file
    assert record.status == ImportStatus.PENDING
    with pytest.raises(InvalidInputError):
        service.confirm_mapping(
            session,
            settings,
            record.id,
            ColumnMapping(date_column=0, description_column=1, amount_column=7),
        )
    with pytest.raises(InvalidInputError):
        # Column 1 holds text: no row gets a date, so nothing would be imported.
        service.confirm_mapping(
            session,
            settings,
            record.id,
            ColumnMapping(date_column=1, description_column=0, amount_column=2),
        )
    with pytest.raises(NotFoundError):
        service.confirm_mapping(
            session,
            settings,
            record.id,
            ColumnMapping(date_column=0, description_column=1, amount_column=2),
            account_id=12345,
        )
    assert session.get_one(ImportFile, record.id).status == ImportStatus.PENDING
    assert _count(session) == 0

    done = service.confirm_mapping(
        session,
        settings,
        record.id,
        ColumnMapping(date_column=0, description_column=1, amount_column=2, negate_amount=True),
    )
    assert done.row_count == 2
    # No header, so there is no source to remember the mapping for.
    assert session.scalar(select(func.count()).select_from(Setting)) == 0


def test_pending_file_that_disappeared(session: Session, settings: Settings) -> None:
    record = service.import_path(
        session, settings, _inbox(settings, "ragu.csv", UNSIGNED_CSV)
    ).import_file
    assert record.stored_name is not None
    (settings.pending_dir / record.stored_name).unlink()
    with pytest.raises(NotFoundError):
        service.preview_import(session, settings, record.id)
    with pytest.raises(NotFoundError):
        service.preview_import(session, settings, 4242)


def test_same_pending_file_again_keeps_waiting(session: Session, settings: Settings) -> None:
    first = service.import_path(session, settings, _inbox(settings, "ragu.csv", UNSIGNED_CSV))
    second = service.import_path(session, settings, _inbox(settings, "ragu.csv", UNSIGNED_CSV))
    assert second.duplicate is True
    assert second.import_file.id == first.import_file.id
    assert _names(settings.inbox_dir) == []
    assert len(_names(settings.pending_dir)) == 1


# --- parser choice ------------------------------------------------------------------------


def test_a_plugin_is_asked_before_the_generic_importer(
    session: Session, settings: Settings
) -> None:
    text = "PLUGIN-CONTOH\n" + SIMPLE_CSV
    outcome = service.import_path(
        session, settings, _inbox(settings, "khusus.csv", text), plugins=[FakePlugin()]
    )
    assert outcome.import_file.source_type == "contoh_plugin"
    assert outcome.import_file.row_count == 1
    assert session.scalars(select(Transaction.description)).all() == ["Dari Plugin Contoh"]

    generic = service.import_path(
        session, settings, _inbox(settings, "umum.csv", SIMPLE_CSV), plugins=[FakePlugin()]
    )
    assert generic.import_file.source_type == "generic_csv"
    assert generic.import_file.row_count == 4


def test_no_source_specific_plugin_ships() -> None:
    # No real sample exists in samples/, so no parser may be invented.
    from bububook.parsers.registry import load_plugins

    assert load_plugins() == []


def test_debit_credit_file_goes_straight_through(session: Session, settings: Settings) -> None:
    outcome = service.import_path(session, settings, _inbox(settings, "dk.csv", DEBIT_CREDIT_CSV))
    assert outcome.import_file.status == ImportStatus.PROCESSED
    assert outcome.import_file.row_count == 3
    assert session.scalar(select(func.sum(Transaction.amount))) == 5_000_000 - 25_000 - 150_501


# --- PDF path -----------------------------------------------------------------------------


def test_pdf_without_ai_fails_with_a_clear_message(session: Session, settings: Settings) -> None:
    write_pdf(settings.inbox_dir / "laporan.pdf", PDF_LINES)
    outcome = service.import_path(session, settings, settings.inbox_dir / "laporan.pdf")
    assert outcome.import_file.status == ImportStatus.FAILED
    assert outcome.import_file.source_type == "pdf_text"
    assert outcome.import_file.error == service.MSG_PDF_AI_OFF
    assert _count(session) == 0
    assert len(_names(settings.failed_dir)) == 1


def test_pdf_with_the_none_provider_fails_like_no_ai(session: Session, settings: Settings) -> None:
    write_pdf(settings.inbox_dir / "laporan.pdf", PDF_LINES)
    outcome = service.import_path(
        session, settings, settings.inbox_dir / "laporan.pdf", ai=NoneProvider()
    )
    assert outcome.import_file.status == ImportStatus.FAILED
    assert outcome.import_file.error == service.MSG_PDF_AI_OFF


def test_pdf_without_transaction_lines_sends_nothing(session: Session, settings: Settings) -> None:
    extractor = FakeExtractor(GOOD_EXTRACTOR_ANSWER)
    write_pdf(settings.inbox_dir / "surat.pdf", ["Yth. Budi Contoh", "Nomor 1234567890123456"])
    outcome = service.import_path(session, settings, settings.inbox_dir / "surat.pdf", ai=extractor)
    assert outcome.import_file.status == ImportStatus.FAILED
    assert outcome.import_file.error == service.MSG_PDF_NO_LINES
    assert extractor.received == []


def test_pdf_ai_failure_fails_the_import_with_its_message(
    session: Session, settings: Settings
) -> None:
    extractor = FakeExtractor(error=AIError("Tidak bisa terhubung ke AI."))
    write_pdf(settings.inbox_dir / "laporan.pdf", PDF_LINES)
    outcome = service.import_path(
        session, settings, settings.inbox_dir / "laporan.pdf", ai=extractor
    )
    assert outcome.import_file.status == ImportStatus.FAILED
    assert outcome.import_file.error == "Tidak bisa terhubung ke AI."
    assert _count(session) == 0


def test_pdf_with_an_extractor_is_imported_and_flagged_for_review(
    session: Session, settings: Settings
) -> None:
    extractor = FakeExtractor(GOOD_EXTRACTOR_ANSWER)
    write_pdf(settings.inbox_dir / "laporan.pdf", PDF_LINES)
    outcome = service.import_path(
        session, settings, settings.inbox_dir / "laporan.pdf", ai=extractor
    )
    assert outcome.import_file.status == ImportStatus.PROCESSED
    assert outcome.import_file.needs_review is True
    assert outcome.import_file.row_count == 2
    # The extractor saw the two transaction lines only: no title, no account number.
    assert extractor.received == [
        ["01/02/2026 Gaji Contoh 5.000.000", "02/02/2026 Kopi Contoh -25.000"]
    ]
    assert extractor.year_hints == [2026]


@pytest.mark.parametrize(
    "answer",
    [
        "maaf, saya tidak bisa",
        '{"transactions": [{"date": "kemarin", "amount": 1, "description": "x"}]}',
        '{"transactions": [{"date": "2026-02-01", "amount": "25000", "description": "x"}]}',
        '{"transactions": [{"date": "2026-02-01", "amount": 1.5, "description": "x"}]}',
        '{"transactions": [{"date": "2026-02-01", "amount": 1, "description": "x", "akun": "1"}]}',
        '{"transactions": []}',
    ],
)
def test_pdf_extractor_answers_are_validated(
    session: Session, settings: Settings, answer: str
) -> None:
    write_pdf(settings.inbox_dir / "laporan.pdf", PDF_LINES)
    outcome = service.import_path(
        session, settings, settings.inbox_dir / "laporan.pdf", ai=FakeExtractor(answer)
    )
    assert outcome.import_file.status == ImportStatus.FAILED
    assert outcome.import_file.needs_review is False
    assert _count(session) == 0


def test_pdf_without_text_and_broken_pdf(session: Session, settings: Settings) -> None:
    write_pdf(settings.inbox_dir / "pindai.pdf", [])
    scanned = service.import_path(
        session,
        settings,
        settings.inbox_dir / "pindai.pdf",
        ai=FakeExtractor(GOOD_EXTRACTOR_ANSWER),
    )
    assert scanned.import_file.error == service.MSG_PDF_NO_TEXT

    settings.inbox_dir.joinpath("rusak.pdf").write_bytes(b"%PDF-1.4 not really")
    broken = service.import_path(session, settings, settings.inbox_dir / "rusak.pdf")
    assert broken.import_file.status == ImportStatus.FAILED
    assert "PDF tidak bisa dibuka" in (broken.import_file.error or "")


# --- inbox helpers ------------------------------------------------------------------------


def test_import_inbox_takes_every_file_but_ignores_temporary_ones(
    session: Session, settings: Settings
) -> None:
    _inbox(settings, "a.csv", SIMPLE_CSV)
    _inbox(settings, "b.csv", OVERLAP_CSV)
    _inbox(settings, ".tersembunyi.csv", SIMPLE_CSV)
    _inbox(settings, "unduhan.csv.crdownload", SIMPLE_CSV)
    _inbox(settings, "~$terbuka.xlsx", "x")
    (settings.inbox_dir / "folder").mkdir()
    outcomes = service.import_inbox(session, settings)
    assert [outcome.import_file.filename for outcome in outcomes] == ["a.csv", "b.csv"]
    assert _count(session) == 6
    assert _names(settings.inbox_dir) == [
        ".tersembunyi.csv",
        "folder",
        "unduhan.csv.crdownload",
        "~$terbuka.xlsx",
    ]


def test_describe_outcome(session: Session, settings: Settings) -> None:
    first = service.import_path(session, settings, _inbox(settings, "a.csv", SIMPLE_CSV))
    assert service.describe_outcome(first) == "a.csv: 4 transaksi baru, 0 duplikat dilewati."
    again = service.import_path(session, settings, _inbox(settings, "a.csv", SIMPLE_CSV))
    assert "sudah pernah diimpor" in service.describe_outcome(again)
    waiting = service.import_path(session, settings, _inbox(settings, "ragu.csv", UNSIGNED_CSV))
    assert "perlu dikonfirmasi" in service.describe_outcome(waiting)
    failed = service.import_path(session, settings, _inbox(settings, "x.json", "{}"))
    assert "gagal" in service.describe_outcome(failed)


def test_list_imports_newest_first(session: Session, settings: Settings) -> None:
    service.import_path(session, settings, _inbox(settings, "a.csv", SIMPLE_CSV))
    service.import_path(session, settings, _inbox(settings, "b.csv", OVERLAP_CSV))
    assert [record.filename for record in service.list_imports(session)] == ["b.csv", "a.csv"]


# --- review fixes (docs/reviews/phase-2.md) ------------------------------------------------


def test_whole_rupiah_amounts_are_not_taken_as_negative(
    session: Session, settings: Settings
) -> None:
    # H1: `Rp 5.000.000,-` is a whole amount. Nothing tells income from expense here, so
    # the file must wait for the user instead of being imported as expenses.
    text = (
        "Tanggal,Keterangan,Jumlah\n"
        '01/02/2026,Gaji Contoh,"Rp 5.000.000,-"\n'
        '02/02/2026,Bonus Contoh,"Rp 250.000,-"\n'
    )
    outcome = service.import_path(session, settings, _inbox(settings, "bulat.csv", text))
    assert outcome.import_file.status == ImportStatus.PENDING
    assert _count(session) == 0

    mapping = ColumnMapping(header_row=0, date_column=0, description_column=1, amount_column=2)
    service.confirm_mapping(session, settings, outcome.import_file.id, mapping)
    rows = session.scalars(select(Transaction).order_by(Transaction.date)).all()
    assert [(row.amount, row.type) for row in rows] == [
        (5_000_000, TransactionType.PEMASUKAN),
        (250_000, TransactionType.PEMASUKAN),
    ]


def _statement(preamble_lines: int, first_day: int, count: int) -> str:
    lines = [f"Laporan Contoh {index},," for index in range(preamble_lines)]
    lines.append("Tanggal,Keterangan,Jumlah")
    lines += [
        f"{first_day + index:02d}/02/2026,Belanja Contoh {first_day + index},-{1000 + index}"
        for index in range(count)
    ]
    return "\n".join(lines) + "\n"


@pytest.mark.parametrize("later_preamble", [0, 1, 3, 6])
def test_a_remembered_mapping_follows_the_header_row(
    session: Session, settings: Settings, later_preamble: int
) -> None:
    # H2: the remembered mapping was made from a file with three lines above the header.
    # A later file of the same source has more or fewer of them; no row may be lost.
    account = _account(session)
    first = service.import_path(
        session,
        settings,
        _inbox(settings, "satu.csv", _statement(3, first_day=1, count=4)),
        account_id=account.id,
    )
    assert first.import_file.row_count == 4
    assert session.scalar(select(func.count()).select_from(Setting)) == 1

    later = service.import_path(
        session,
        settings,
        _inbox(settings, "dua.csv", _statement(later_preamble, first_day=10, count=12)),
    )
    assert later.import_file.status == ImportStatus.PROCESSED
    assert later.import_file.account_id == account.id
    assert later.import_file.row_count == 12
    assert later.import_file.mapping is not None
    assert later.import_file.mapping["mapping"]["header_row"] == later_preamble
    assert service.skipped_rows_of(later.import_file) == 0
    assert _count(session) == 16


class _OverflowPlugin(FakePlugin):
    """Rows that pass the parser but cannot be stored: the flush itself fails."""

    def parse(self, path: Path) -> list[RawTransaction]:
        return [RawTransaction(date=date(2026, 2, 7), amount=10**30, description="Contoh")]


def test_a_database_error_still_files_the_import_as_failed(
    session: Session, settings: Settings
) -> None:
    # M2: after a failed flush the session must be rolled back before the record is read.
    source = _inbox(settings, "plugin.csv", "PLUGIN-CONTOH\nisi contoh\n")
    outcome = service.import_path(session, settings, source, plugins=[_OverflowPlugin()])
    record = outcome.import_file
    assert record.status == ImportStatus.FAILED
    assert record.source_type == "contoh_plugin"
    assert record.error is not None and "tak terduga" in record.error
    assert _names(settings.inbox_dir) == []
    assert _names(settings.failed_dir) == [record.stored_name]
    assert _count(session) == 0
    # The session keeps working, and the file may be tried again.
    again = service.import_path(
        session,
        settings,
        _inbox(settings, "plugin.csv", "PLUGIN-CONTOH\nisi contoh\n"),
        plugins=[FakePlugin()],
    )
    assert again.import_file.id == record.id
    assert again.import_file.status == ImportStatus.PROCESSED


def test_skipped_rows_are_counted_and_reported(session: Session, settings: Settings) -> None:
    # M1: the total row of this file has no date. It is left out, and that is visible.
    outcome = service.import_path(session, settings, _inbox(settings, "dk.csv", DEBIT_CREDIT_CSV))
    assert outcome.import_file.row_count == 3
    assert service.skipped_rows_of(outcome.import_file) == 1
    assert service.describe_outcome(outcome) == (
        "dk.csv: 3 transaksi baru, 0 duplikat dilewati. 1 baris tidak terbaca."
    )
    clean = service.import_path(session, settings, _inbox(settings, "a.csv", SIMPLE_CSV))
    assert service.skipped_rows_of(clean.import_file) == 0


def test_skipped_rows_are_counted_after_a_confirmed_mapping(
    session: Session, settings: Settings
) -> None:
    text = UNSIGNED_CSV + "Catatan,baris ini bukan transaksi,\n"
    record = service.import_path(session, settings, _inbox(settings, "ragu.csv", text)).import_file
    assert record.status == ImportStatus.PENDING
    mapping = ColumnMapping(header_row=0, date_column=0, description_column=1, amount_column=2)
    confirmed = service.confirm_mapping(session, settings, record.id, mapping)
    assert confirmed.row_count == 2
    assert service.skipped_rows_of(confirmed) == 1


def test_a_file_above_the_size_limit_fails_with_a_message(
    session: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    # M6: the inbox and the CLI get the same limit as an upload.
    monkeypatch.setattr(service, "MAX_IMPORT_BYTES", 10)
    outcome = service.import_path(session, settings, _inbox(settings, "besar.csv", SIMPLE_CSV))
    assert outcome.import_file.status == ImportStatus.FAILED
    assert outcome.import_file.error == service.MSG_TOO_LARGE
    assert outcome.import_file.source_type == "generic_csv"
    assert _names(settings.inbox_dir) == []
    assert len(_names(settings.failed_dir)) == 1
    assert _count(session) == 0


def test_zero_fillers_in_a_debit_credit_pair(session: Session, settings: Settings) -> None:
    text = (
        "Tanggal;Uraian;Debit;Kredit\n"
        "01/02/2026;Gaji Contoh;0,00;5.000.000,00\n"
        "02/02/2026;Kopi Contoh;25.000,00;0,00\n"
    )
    outcome = service.import_path(session, settings, _inbox(settings, "nol.csv", text))
    assert outcome.import_file.status == ImportStatus.PROCESSED
    amounts = session.scalars(select(Transaction.amount).order_by(Transaction.date)).all()
    assert list(amounts) == [5_000_000, -25_000]


def test_dash_fillers_in_a_debit_credit_pair_wait_for_the_user(
    session: Session, settings: Settings
) -> None:
    # A `-` is not a number, so the columns are not trusted and nothing is imported unasked.
    text = (
        "Tanggal;Uraian;Debit;Kredit\n"
        "01/02/2026;Gaji Contoh;-;5.000.000,00\n"
        "02/02/2026;Kopi Contoh;25.000,00;-\n"
    )
    outcome = service.import_path(session, settings, _inbox(settings, "strip.csv", text))
    assert outcome.import_file.status == ImportStatus.PENDING
    assert _count(session) == 0


def test_a_move_that_fails_does_not_lose_or_repeat_the_import(
    session: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(source: Path, target: Path) -> None:
        raise PermissionError("berkas sedang dipakai")

    source = _inbox(settings, "mutasi.csv", SIMPLE_CSV)
    with monkeypatch.context() as patch:
        patch.setattr(service, "_move", refuse)
        first = service.import_path(session, settings, source)
    assert first.import_file.status == ImportStatus.PROCESSED
    assert _names(settings.inbox_dir) == ["mutasi.csv"]
    assert _count(session) == 4

    # The next start finds the file again: it is recognized, nothing is added, and it is
    # put away this time.
    again = service.import_path(session, settings, source)
    assert again.duplicate is True
    assert _count(session) == 4
    assert _names(settings.inbox_dir) == []
    assert _names(settings.processed_dir) == [first.import_file.stored_name]


# --- review fixes (Phase 3) ---------------------------------------------------------------


def test_a_pdf_answer_with_more_rows_than_lines_fails_the_import(
    session: Session, settings: Settings
) -> None:
    row = '{"date": "2026-02-01", "amount": 5000000, "description": "Gaji Contoh"}'
    answer = '{"transactions": [' + ", ".join([row] * 3) + "]}"
    write_pdf(settings.inbox_dir / "laporan.pdf", PDF_LINES)
    outcome = service.import_path(
        session, settings, settings.inbox_dir / "laporan.pdf", ai=FakeExtractor(answer)
    )
    assert outcome.import_file.status == ImportStatus.FAILED
    assert "lebih banyak" in (outcome.import_file.error or "")
    assert _count(session) == 0


def test_a_pdf_row_with_an_amount_that_is_on_no_line_is_not_imported(
    session: Session, settings: Settings
) -> None:
    answer = (
        '{"transactions": ['
        '{"date": "2026-02-01", "amount": 5000000, "description": "Gaji Contoh"},'
        '{"date": "2026-02-02", "amount": -7500000, "description": "Transfer karangan"}'
        "]}"
    )
    write_pdf(settings.inbox_dir / "laporan.pdf", PDF_LINES)
    outcome = service.import_path(
        session, settings, settings.inbox_dir / "laporan.pdf", ai=FakeExtractor(answer)
    )
    assert outcome.import_file.status == ImportStatus.PROCESSED
    assert outcome.import_file.row_count == 1
    assert session.scalars(select(Transaction.amount)).all() == [5_000_000]


def test_a_pdf_row_on_a_day_that_its_line_does_not_name_is_not_imported(
    session: Session, settings: Settings
) -> None:
    # Phase 3 M3: the amount is real, but the line with it is dated 02/02, not 17/03.
    answer = (
        '{"transactions": ['
        '{"date": "2026-02-01", "amount": 5000000, "description": "Gaji Contoh"},'
        '{"date": "2026-03-17", "amount": -25000, "description": "Kopi Contoh"}'
        "]}"
    )
    write_pdf(settings.inbox_dir / "laporan.pdf", PDF_LINES)
    outcome = service.import_path(
        session, settings, settings.inbox_dir / "laporan.pdf", ai=FakeExtractor(answer)
    )
    assert outcome.import_file.status == ImportStatus.PROCESSED
    assert outcome.import_file.needs_review is True
    assert outcome.import_file.row_count == 1
    # The row that was left out is counted, so the result page can say so.
    assert service.skipped_rows_of(outcome.import_file) == 1
    assert session.scalars(select(Transaction.amount)).all() == [5_000_000]


def test_a_pdf_whose_rows_all_match_their_lines_reports_nothing_left_out(
    session: Session, settings: Settings
) -> None:
    write_pdf(settings.inbox_dir / "laporan.pdf", PDF_LINES)
    outcome = service.import_path(
        session,
        settings,
        settings.inbox_dir / "laporan.pdf",
        ai=FakeExtractor(GOOD_EXTRACTOR_ANSWER),
    )
    assert outcome.import_file.row_count == 2
    assert outcome.import_file.needs_review is True
    assert service.skipped_rows_of(outcome.import_file) == 0
