"""Import pipeline (build spec 7.1).

hash the file -> skip if already imported -> find the parser (plugin, generic
CSV/XLSX, PDF text) -> insert the rows that are new -> move the file to
`processed/` or `failed/`. A CSV/XLSX file whose columns could not be guessed
safely waits in `pending/` until the user confirms the mapping.

Privacy: nothing here logs file names, descriptions, or any other statement
content. Log lines carry the import id, the status, and counts only.
"""

import hashlib
import json
import logging
import os
import re
import shutil
import threading
import time
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from bububook.ai.base import MAX_BATCH, AIError, AIProvider
from bububook.core.settings import Settings
from bububook.models import Account, ImportFile, Setting, Transaction
from bububook.models.enums import ImportStatus, TransactionType
from bububook.parsers.base import ParseError, RawTransaction, StatementParser
from bububook.parsers.generic_csv import (
    CONFIDENT,
    MAX_DESCRIPTION_LENGTH,
    ColumnMapping,
    Grid,
    ParsedTable,
    column_names,
    data_rows,
    detect_columns,
    find_header_row,
    has_mixed_date_order,
    header_signature,
    mapping_fits,
    parse_grid,
    preview_rows,
    read_grid,
    source_type_for,
)
from bububook.parsers.pdf_text import (
    MAX_CANDIDATE_LINES,
    SOURCE_PDF,
    candidate_lines,
    extract_pdf_text,
    parse_extracted_json,
    verify_rows,
    year_hint,
)
from bububook.parsers.registry import file_kind, find_plugin, load_plugins, read_head_text
from bububook.services import checkins
from bububook.services.categorize import categorize_transactions
from bububook.services.errors import ConflictError, InvalidInputError, NotFoundError
from bububook.services.ledger import sync_ledger
from bububook.services.names import name_key
from bububook.services.strategy_changes import apply_due
from bububook.services.transactions import latest_allowed_date

logger = logging.getLogger(__name__)

SOURCE_UNKNOWN = "unknown"
MAPPING_SETTING_PREFIX = "import.mapping."
STAGING_PREFIX = "staging-"
STAGING_MIN_AGE_SECONDS = 60.0
DEFAULT_HISTORY_PAGE = 200
MAX_HISTORY_PAGE = 500
HASH_CHUNK = 1024 * 1024
# The same limit for every way in: upload, inbox, and the CLI.
MAX_IMPORT_BYTES = 25 * 1024 * 1024
QUERY_CHUNK = 500

MSG_UNSUPPORTED = "Jenis berkas ini belum didukung. Gunakan CSV, XLSX, atau PDF."
MSG_TOO_LARGE = "Berkas terlalu besar. Batasnya 25 MB."
MSG_EMPTY = "Berkas ini kosong atau tidak berisi baris transaksi."
MSG_NO_TRANSACTIONS = "Tidak ada transaksi yang bisa dibaca dari berkas ini."
MSG_PDF_NO_TEXT = (
    "PDF ini tidak berisi teks yang bisa dibaca (mungkin hasil pindai). "
    "Unduh mutasi dalam bentuk CSV atau XLSX, lalu impor lagi."
)
MSG_PDF_AI_OFF = (
    "PDF ini belum dikenali dan AI sedang nonaktif. Aktifkan AI di Pengaturan, "
    "atau unduh mutasi dalam bentuk CSV atau XLSX, lalu impor lagi."
)
MSG_PDF_NO_LINES = (
    "Tidak ada baris transaksi (tanggal dan jumlah) yang bisa dikenali di PDF ini. "
    "Unduh mutasi dalam bentuk CSV atau XLSX, lalu impor lagi."
)
MSG_PDF_TOO_LONG = (
    "PDF ini terlalu panjang untuk dibaca dengan AI. "
    "Unduh mutasi dalam bentuk CSV atau XLSX, lalu impor lagi."
)
MSG_ALL_FAR_FUTURE = (
    "Semua transaksi di berkas ini bertanggal lebih dari setahun ke depan. "
    "Coba periksa lagi tanggal di berkasnya."
)
MSG_UNEXPECTED = "Terjadi kesalahan tak terduga saat membaca berkas ({kind})."
MSG_NOT_KEPT = (
    "Berkas ini perlu konfirmasi kolom, tetapi tidak bisa disimpan ke folder data. "
    "Periksa izin dan ruang kosong folder data, lalu impor lagi."
)

# One import at a time: the inbox watcher, uploads, and the CLI share the folders and the
# database, and two workers must never pick up the same file.
_IMPORT_LOCK = threading.RLock()

_UNSAFE_NAME = re.compile(r"[^A-Za-z0-9._ -]+")
# For a name that is only shown: `\w` is every letter and digit, not just ASCII.
_UNSAFE_DISPLAY_NAME = re.compile(r"[^\w. -]+")


@dataclass(frozen=True, slots=True)
class ImportOutcome:
    import_file: ImportFile
    # True when this exact file was imported before and nothing was done.
    duplicate: bool = False


# ---------------------------------------------------------------------------
# Deduplication
# ---------------------------------------------------------------------------


def normalize_description(description: str) -> str:
    """Case and spacing never make two descriptions different."""
    return " ".join(description.casefold().split())


def compute_dedup_hash(
    account_id: int | None, when: Any, amount: int, description: str, occurrence: int = 0
) -> str:
    """sha256 of account + date + amount + normalized description (build spec 6).

    `occurrence` counts identical rows inside one file (two equal purchases on one day
    are both real). The first one hashes exactly as the spec says; later ones add their
    number, so a file that overlaps an earlier one still matches row for row.
    """
    parts = [
        str(account_id or 0),
        when.isoformat(),
        str(amount),
        normalize_description(description),
    ]
    if occurrence:
        parts.append(str(occurrence))
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def dedup_hashes(rows: Sequence[RawTransaction], account_id: int | None) -> list[str]:
    seen: Counter[tuple[Any, int, str]] = Counter()
    hashes: list[str] = []
    for row in rows:
        key = (row.date, row.amount, normalize_description(row.description))
        hashes.append(
            compute_dedup_hash(account_id, row.date, row.amount, row.description, seen[key])
        )
        seen[key] += 1
    return hashes


def insert_new_transactions(
    session: Session,
    rows: Sequence[RawTransaction],
    *,
    account_id: int | None,
    import_file_id: int,
) -> tuple[int, int]:
    """Add the rows that are not in the database yet. Returns (added, duplicates)."""
    hashes = dedup_hashes(rows, account_id)
    known: set[str] = set()
    for start in range(0, len(hashes), QUERY_CHUNK):
        chunk = hashes[start : start + QUERY_CHUNK]
        known.update(
            session.scalars(select(Transaction.dedup_hash).where(Transaction.dedup_hash.in_(chunk)))
        )
    added = 0
    for row, dedup_hash in zip(rows, hashes, strict=True):
        if dedup_hash in known:
            continue
        known.add(dedup_hash)
        session.add(
            Transaction(
                account_id=account_id,
                import_file_id=import_file_id,
                date=row.date,
                type=TransactionType.PEMASUKAN if row.amount > 0 else TransactionType.PENGELUARAN,
                amount=row.amount,
                description=row.description[:MAX_DESCRIPTION_LENGTH],
                merchant=row.merchant,
                dedup_hash=dedup_hash,
            )
        )
        added += 1
    return added, len(rows) - added


# ---------------------------------------------------------------------------
# Files and folders
# ---------------------------------------------------------------------------


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(HASH_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _clean_name(name: str, unsafe: re.Pattern[str]) -> str:
    # Windows drops dots and spaces at the end of a file name: so does this.
    base = Path(name.replace("\\", "/")).name.strip().rstrip(". ") or "berkas"
    suffix = Path(base).suffix[:10]
    stem = base[: len(base) - len(suffix)] if suffix else base
    cleaned = unsafe.sub("_", stem).strip(" .")[:100] or "berkas"
    return (cleaned + unsafe.sub("", suffix)).rstrip(". ")


def safe_filename(name: str) -> str:
    """A file name that is safe to store on any disk: no folders, plain ASCII only."""
    return _clean_name(name, _UNSAFE_NAME)


def display_filename(name: str) -> str:
    """The name shown in the import history: no folders, letters of any alphabet kept."""
    return _clean_name(name, _UNSAFE_DISPLAY_NAME)


def staging_path(settings: Settings, name: str) -> Path:
    """Where an upload or a copy is written before the pipeline takes it."""
    settings.ensure_data_dirs()
    suffix = _UNSAFE_NAME.sub("", Path(name).suffix[:10])
    return settings.pending_dir / f"{STAGING_PREFIX}{uuid.uuid4().hex}{suffix}"


def stage_copy(settings: Settings, source: Path) -> Path:
    """Copy a file the user owns, so the original is never moved or changed."""
    target = staging_path(settings, source.name)
    shutil.copyfile(source, target)
    return target


def clean_staging(settings: Settings, *, now: float | None = None) -> None:
    """Remove copies left behind by a run that was stopped half way.

    A copy younger than a minute is left alone: `bububook import` in another process
    may be reading it right now (the import lock holds inside one process only).
    """
    if not settings.pending_dir.is_dir():
        return
    newest_to_remove = (time.time() if now is None else now) - STAGING_MIN_AGE_SECONDS
    for leftover in settings.pending_dir.glob(f"{STAGING_PREFIX}*"):
        try:
            if leftover.stat().st_mtime > newest_to_remove:
                continue
            leftover.unlink(missing_ok=True)
        except OSError:
            continue  # gone, or held by the process that is using it


def _folder_for(settings: Settings, status: ImportStatus) -> Path:
    return {
        ImportStatus.PENDING: settings.pending_dir,
        ImportStatus.PROCESSED: settings.processed_dir,
        ImportStatus.FAILED: settings.failed_dir,
    }[status]


def stored_path(settings: Settings, record: ImportFile) -> Path | None:
    if not record.stored_name:
        return None
    return _folder_for(settings, record.status) / record.stored_name


def _move(source: Path, target: Path) -> None:
    if source == target:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(source, target)
    except OSError:
        # Another drive, for example: copy, then remove the original.
        shutil.copyfile(source, target)
        source.unlink()


def _file_away(settings: Settings, record: ImportFile, path: Path) -> bool:
    """Move the file to the folder that matches the record's status. Never raises.

    False when the file could not be moved and is still where it was.
    """
    target = stored_path(settings, record)
    if target is None:
        return True
    try:
        _move(path, target)
    except OSError as exc:
        logger.warning("import %s: could not move the file (%s)", record.id, type(exc).__name__)
        return False
    return True


# ---------------------------------------------------------------------------
# Remembered mappings ("remember it per source")
# ---------------------------------------------------------------------------


def _load_remembered(
    session: Session, signature: str | None
) -> tuple[ColumnMapping, int | None] | None:
    if signature is None:
        return None
    row = session.scalar(select(Setting).where(Setting.key == MAPPING_SETTING_PREFIX + signature))
    if row is None:
        return None
    try:
        data = json.loads(row.value)
        mapping = ColumnMapping.model_validate(data["mapping"])
        account_id = data.get("account_id")
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(account_id, int) or session.get(Account, account_id) is None:
        account_id = None
    return mapping, account_id


def _remember(
    session: Session, signature: str | None, mapping: ColumnMapping, account_id: int | None
) -> None:
    if signature is None:
        return
    key = MAPPING_SETTING_PREFIX + signature
    value = json.dumps({"mapping": mapping.model_dump(), "account_id": account_id})
    row = session.scalar(select(Setting).where(Setting.key == key))
    if row is None:
        session.add(Setting(key=key, value=value))
    else:
        row.value = value


def forget_account(session: Session, account_id: int) -> None:
    """Take a deleted account out of the remembered mappings. The caller commits.

    The mappings keep the account by id, and SQLite hands a freed id to the next
    account: without this, a new account would inherit the files of the deleted one.
    """
    remembered = select(Setting).where(
        Setting.key.startswith(MAPPING_SETTING_PREFIX, autoescape=True)
    )
    for row in session.scalars(remembered):
        try:
            data = json.loads(row.value)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("account_id") == account_id:
            data["account_id"] = None
            row.value = json.dumps(data)


# ---------------------------------------------------------------------------
# The pipeline
# ---------------------------------------------------------------------------


def _check_account(session: Session, account_id: int | None) -> None:
    if account_id is not None and session.get(Account, account_id) is None:
        raise NotFoundError("Akun tidak ditemukan.")


def _categorize_import(session: Session, import_id: int, ai: AIProvider | None) -> None:
    """Categorize the rows a file just added. Never raises: the import already succeeded."""
    try:
        categorize_transactions(session, ai, import_file_id=import_id)
    except Exception as exc:
        session.rollback()
        # Rows without a category are picked up by the next categorization run.
        logger.error("import %s: categorization stopped with %s", import_id, type(exc).__name__)


def _sync_ledger(session: Session, import_id: int) -> None:
    """Split imported incomes into Pos Dana and give expenses their fund. Never raises."""
    try:
        sync_ledger(session)
    except Exception as exc:
        session.rollback()
        # The next start of the app repeats this for whatever is still missing.
        logger.error("import %s: allocation stopped with %s", import_id, type(exc).__name__)


def _feed_bubu(session: Session, record: ImportFile, today: date | None) -> None:
    """An import that added transactions counts as a record on the day it was done.

    The dates inside the file do not matter, and a file that brought nothing new does
    not count. Never raises: the import itself is already saved.
    """
    if record.status != ImportStatus.PROCESSED or record.row_count <= 0:
        return
    try:
        checkins.mark_recorded(session, today)
        session.commit()
    except Exception as exc:
        session.rollback()
        logger.error("import %s: check-in stopped with %s", record.id, type(exc).__name__)


def _drop_far_future(
    record: ImportFile, rows: Sequence[RawTransaction], today: date | None
) -> Sequence[RawTransaction]:
    """Leave out rows dated more than a year ahead, and count them on the import.

    Such a date is a misread year; the row would sit in a month nobody opens. The same
    limit holds for a transaction typed in by hand (`transactions.check_not_far_ahead`).
    """
    latest = latest_allowed_date(today or checkins.current_day())
    kept = [row for row in rows if row.date <= latest]
    dropped = len(rows) - len(kept)
    if dropped:
        record.mapping = {**(record.mapping or {}), "future_rows": dropped}
    return kept


def future_rows_of(record: ImportFile) -> int:
    """How many rows were left out because their date is more than a year ahead."""
    value = (record.mapping or {}).get("future_rows")
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _log_processed(record: ImportFile) -> None:
    """Counts only (CLAUDE.md): what was left out is in the log on every path."""
    logger.info(
        "import %s: processed, %d new, %d duplicate, %d skipped, %d far ahead",
        record.id,
        record.row_count,
        record.duplicate_count,
        skipped_rows_of(record),
        future_rows_of(record),
    )


def _finish(
    session: Session,
    settings: Settings,
    record: ImportFile,
    path: Path,
    rows: Sequence[RawTransaction],
    *,
    account_id: int | None,
    ai: AIProvider | None,
    today: date | None,
) -> None:
    if not rows:
        raise ParseError(MSG_NO_TRANSACTIONS)
    rows = _drop_far_future(record, rows, today)
    if not rows:
        raise ParseError(MSG_ALL_FAR_FUTURE)
    added, duplicates = insert_new_transactions(
        session, rows, account_id=account_id, import_file_id=record.id
    )
    record.account_id = account_id
    record.row_count = added
    record.duplicate_count = duplicates
    record.status = ImportStatus.PROCESSED
    record.error = None
    session.commit()
    _file_away(settings, record, path)
    _log_processed(record)
    if added:
        _categorize_import(session, record.id, ai)
        _sync_ledger(session, record.id)


def _fail(
    session: Session, settings: Settings, record: ImportFile, path: Path, message: str
) -> None:
    record.status = ImportStatus.FAILED
    record.error = message
    record.row_count = 0
    record.duplicate_count = 0
    record.needs_review = False
    session.commit()
    _file_away(settings, record, path)
    logger.info("import %s: failed", record.id)


def _mapping_blob(
    mapping: ColumnMapping | None,
    confidence: float,
    signature: str | None,
    parsed: ParsedTable | None = None,
) -> dict[str, Any]:
    return {
        "mapping": mapping.model_dump() if mapping is not None else None,
        "confidence": confidence,
        "signature": signature,
        # Data rows without a readable date or amount (totals, notes, wrapped lines),
        # and the two reasons the parser knows. The same on every path of a table file.
        "skipped_rows": parsed.skipped_rows if parsed is not None else 0,
        "skipped_date_rows": parsed.skipped_dates if parsed is not None else 0,
        "skipped_amount_rows": parsed.skipped_amounts if parsed is not None else 0,
    }


def skipped_rows_of(record: ImportFile) -> int:
    """How many data rows of the file were left out because they could not be read."""
    value = (record.mapping or {}).get("skipped_rows")
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _process_table(
    session: Session,
    settings: Settings,
    record: ImportFile,
    path: Path,
    account_id: int | None,
    ai: AIProvider | None,
    today: date | None,
) -> None:
    record.source_type = source_type_for(path)
    grid = read_grid(path)
    detection = detect_columns(grid)
    remembered = _load_remembered(session, detection.signature)
    if remembered is not None:
        # The header may sit on another row than in the file the mapping was made from
        # (a longer or shorter preamble): the columns are remembered, the row is not.
        remembered = (
            remembered[0].model_copy(update={"header_row": find_header_row(grid)}),
            remembered[1],
        )
    if remembered is not None and mapping_fits(grid, remembered[0]):
        # The same kind of file as one the user confirmed before: reuse the columns, and
        # the account too unless another one was named, so overlapping files still match.
        mapping, remembered_account = remembered
        if account_id is None:
            account_id = remembered_account
        elif account_id != remembered_account:
            _remember(session, detection.signature, mapping, account_id)
        parsed = parse_grid(grid, mapping)
        record.mapping = _mapping_blob(mapping, 1.0, detection.signature, parsed)
        _finish(
            session,
            settings,
            record,
            path,
            parsed.transactions,
            account_id=account_id,
            ai=ai,
            today=today,
        )
        return
    if detection.mapping is None and not data_rows(grid, None):
        raise ParseError(MSG_EMPTY)
    if detection.mapping is not None and detection.confidence >= CONFIDENT:
        parsed = parse_grid(grid, detection.mapping)
        record.mapping = _mapping_blob(
            detection.mapping, detection.confidence, detection.signature, parsed
        )
        if account_id is not None:
            _remember(session, detection.signature, detection.mapping, account_id)
        _finish(
            session,
            settings,
            record,
            path,
            parsed.transactions,
            account_id=account_id,
            ai=ai,
            today=today,
        )
        return
    # Not sure enough: keep the file and let the user confirm the columns.
    record.mapping = _mapping_blob(detection.mapping, detection.confidence, detection.signature)
    record.account_id = account_id
    record.status = ImportStatus.PENDING
    session.commit()
    if not _file_away(settings, record, path):
        # A waiting import is read again from `pending/` when the user confirms the
        # columns. Without its file there it could never be previewed, so it fails now,
        # with a message, and the same file can simply be imported again.
        record.status = ImportStatus.FAILED
        record.error = MSG_NOT_KEPT
        session.commit()
        logger.info("import %s: failed, the file could not be kept", record.id)
        return
    logger.info("import %s: waiting for column mapping", record.id)


def _process_pdf(
    session: Session,
    settings: Settings,
    record: ImportFile,
    path: Path,
    account_id: int | None,
    ai: AIProvider | None,
    today: date | None,
) -> None:
    record.source_type = SOURCE_PDF
    text = extract_pdf_text(path)
    if not text.strip():
        raise ParseError(MSG_PDF_NO_TEXT)
    if ai is None or not ai.enabled:
        raise ParseError(MSG_PDF_AI_OFF)
    # The provider never gets the statement: only the lines with a date and an amount,
    # numbers masked, without the lines about the holder, the account, or its balance.
    lines = candidate_lines(text)
    if not lines:
        raise ParseError(MSG_PDF_NO_LINES)
    if len(lines) > MAX_CANDIDATE_LINES:
        raise ParseError(MSG_PDF_TOO_LONG)
    year = year_hint(text)
    rows: list[RawTransaction] = []
    dropped = undated = 0
    for start in range(0, len(lines), MAX_BATCH):
        try:
            batch = lines[start : start + MAX_BATCH]
            answer = ai.extract_transactions(batch, year)
        except AIError as exc:
            raise ParseError(exc.message) from exc
        # The answer may only hold what the lines of this batch hold: the amount, and
        # the day and month on the same line.
        checked = verify_rows(parse_extracted_json(answer), batch)
        rows.extend(checked.rows)
        dropped += checked.dropped
        undated += checked.undated
    # Every AI-read statement is flagged for review; a row whose date could not be
    # held against its line (`undated`) is one more reason, never a reason to drop it.
    record.needs_review = True
    if dropped:
        # Shown with the result, like the unreadable rows of a CSV: nothing goes missing
        # without a trace.
        record.mapping = {**(record.mapping or {}), "skipped_rows": dropped}
    logger.info(
        "import %s: %s rows kept, %s dropped by the line check, %s without a readable date",
        record.id,
        len(rows),
        dropped,
        undated,
    )
    _finish(session, settings, record, path, rows, account_id=account_id, ai=ai, today=today)


def import_path(
    session: Session,
    settings: Settings,
    path: Path,
    *,
    original_name: str | None = None,
    account_id: int | None = None,
    ai: AIProvider | None = None,
    plugins: Sequence[StatementParser] | None = None,
    today: date | None = None,
) -> ImportOutcome:
    """Run the pipeline on one file. The file is moved out of where it was.

    Pass a file in `inbox/`, or a copy made with `stage_copy`: never a file the user
    keeps somewhere else. `today` is the day of the import (None: this machine's date);
    an import that adds transactions feeds Bubu on that day.
    """
    with _IMPORT_LOCK:
        if not path.is_file():
            raise NotFoundError("Berkas tidak ditemukan.")
        # The watcher and the CLI have no request in front of them: a strategy change
        # whose month has come must be in force before incomes are split.
        apply_due(session, today or checkins.current_day())
        _check_account(session, account_id)
        settings.ensure_data_dirs()
        digest = sha256_of(path)
        filename = display_filename(original_name or path.name)
        stored_name = f"{digest[:12]}_{safe_filename(original_name or path.name)}"
        record = session.scalar(select(ImportFile).where(ImportFile.sha256 == digest))
        if record is not None:
            waiting_for_user = record.status == ImportStatus.PENDING and record.mapping is not None
            if record.status == ImportStatus.PROCESSED or waiting_for_user:
                # Same bytes as a file we already have: put it where that one lives.
                if record.stored_name is None:
                    record.stored_name = stored_name
                    session.commit()
                _file_away(settings, record, path)
                logger.info("import %s: same file again, skipped", record.id)
                return ImportOutcome(record, duplicate=True)
            # A failed import may be tried again (for example after AI was switched on).
            # The copy kept from the earlier try has the same bytes and is not needed twice.
            earlier = stored_path(settings, record)
            if earlier is not None and earlier != path:
                earlier.unlink(missing_ok=True)
            record.filename = filename
        else:
            record = ImportFile(filename=filename, sha256=digest, source_type=SOURCE_UNKNOWN)
            session.add(record)
        record.status = ImportStatus.PENDING
        record.error = None
        record.mapping = None
        record.needs_review = False
        record.stored_name = stored_name
        session.commit()
        record_id = record.id

        # Kept outside the record: a rollback forgets what was set on it.
        source_type = SOURCE_UNKNOWN
        try:
            kind = file_kind(path)
            if kind in ("csv", "xlsx"):
                source_type = source_type_for(path)
            elif kind == "pdf":
                source_type = SOURCE_PDF
            if path.stat().st_size > MAX_IMPORT_BYTES:
                raise ParseError(MSG_TOO_LARGE)
            active_plugins = list(plugins) if plugins is not None else load_plugins()
            plugin = (
                find_plugin(path, read_head_text(path), active_plugins) if active_plugins else None
            )
            if plugin is not None:
                source_type = plugin.source_type
                record.source_type = source_type
                _finish(
                    session,
                    settings,
                    record,
                    path,
                    plugin.parse(path),
                    account_id=account_id,
                    ai=ai,
                    today=today,
                )
            elif kind in ("csv", "xlsx"):
                _process_table(session, settings, record, path, account_id, ai, today)
            elif kind == "pdf":
                _process_pdf(session, settings, record, path, account_id, ai, today)
            else:
                raise ParseError(MSG_UNSUPPORTED)
        except Exception as exc:
            if isinstance(exc, ParseError):
                message = exc.message
            else:
                # The exception text may quote the statement, so only its type is kept.
                message = MSG_UNEXPECTED.format(kind=type(exc).__name__)
                logger.error("import %s: unexpected %s", record_id, type(exc).__name__)
            # Roll back first: after a failed flush the record cannot even be read.
            session.rollback()
            record = session.get_one(ImportFile, record_id)
            record.source_type = source_type
            _fail(session, settings, record, path, message)
        _feed_bubu(session, record, today)
        return ImportOutcome(record)


def import_inbox(
    session: Session,
    settings: Settings,
    *,
    ai: AIProvider | None = None,
) -> list[ImportOutcome]:
    """Import every file that sits in `inbox/` right now."""
    return [import_path(session, settings, path, ai=ai) for path in inbox_files(settings)]


def is_ignored(path: Path) -> bool:
    """Hidden files and half-written downloads are left alone."""
    name = path.name
    return (
        name.startswith((".", "~$"))
        or path.suffix.lower() in {".tmp", ".part", ".crdownload", ".download"}
        or name.lower() in {"thumbs.db", "desktop.ini", "readme.md", "readme.txt", "baca-dulu.txt"}
    )


def inbox_files(settings: Settings) -> list[Path]:
    if not settings.inbox_dir.is_dir():
        return []
    return sorted(
        path for path in settings.inbox_dir.iterdir() if path.is_file() and not is_ignored(path)
    )


STATEMENTS_NOTE_NAME = "BACA-DULU.txt"
_STATEMENTS_NOTE = """Folder rekening BubuBook
========================

Taruh berkas mutasi di sini: CSV, XLSX, atau PDF dari bank, dompet digital,
atau marketplace. Selagi BubuBook berjalan, berkas dibaca otomatis dan
transaksinya masuk ke Riwayat Transaksi. Berkas yang sudah dibaca dipindahkan
ke folder "processed", jadi folder ini kosong lagi.

Boleh membuat subfolder. Kalau nama subfolder sama dengan nama sebuah akun di
BubuBook (menu Pengaturan, bagian Akun), transaksi dari berkas di dalamnya
dicatat ke akun itu. Berkas tanpa subfolder akun memakai akun yang terakhir
dipakai untuk sumber yang sama, kalau ada.

Hasil tiap berkas terlihat di menu Impor. Berkas yang kolomnya belum dikenali
menunggu di sana sampai kamu memilih kolomnya. PDF hanya bisa dibaca kalau AI
diaktifkan.
"""


def in_hidden_folder(root: Path, path: Path) -> bool:
    """True for a file below `root` that sits in a folder whose name starts with a dot."""
    try:
        parts = path.relative_to(root).parts[:-1]
    except ValueError:
        return False
    return any(part.startswith(".") for part in parts)


def statement_files(settings: Settings, root: Path | None = None) -> list[Path]:
    """Every file under `data/rekening/` (or under `root` inside it), subfolders included."""
    base = settings.statements_dir
    start = root or base
    if not start.is_dir():
        return []
    return sorted(
        path
        for path in start.rglob("*")
        if path.is_file() and not is_ignored(path) and not in_hidden_folder(base, path)
    )


def watched_files(settings: Settings) -> list[Path]:
    """What the watcher and `bububook import` pick up: the inbox, then the statements folder."""
    return [*inbox_files(settings), *statement_files(settings)]


def ensure_statements_note(settings: Settings) -> None:
    """Leave a short guide in the statements folder. Never replaces a file that is there."""
    note = settings.statements_dir / STATEMENTS_NOTE_NAME
    try:
        if not note.exists():
            settings.statements_dir.mkdir(parents=True, exist_ok=True)
            note.write_text(_STATEMENTS_NOTE, encoding="utf-8")
    except OSError:
        pass  # a read-only folder must not stop the app


def statement_account_id(session: Session, settings: Settings, path: Path) -> int | None:
    """The account a file in `data/rekening/<name>/...` belongs to, or None.

    The first subfolder is compared with the account names (`name_key`). No match, a
    file directly in the folder, or a name two accounts share: no account. An account
    is never created from a folder name.
    """
    try:
        parts = path.relative_to(settings.statements_dir).parts
    except ValueError:
        return None
    if len(parts) < 2:
        return None
    wanted = name_key(parts[0])
    matches = [
        account_id
        for account_id, name in session.execute(select(Account.id, Account.name))
        if name_key(name) == wanted
    ]
    return matches[0] if len(matches) == 1 else None


# ---------------------------------------------------------------------------
# History, preview, and mapping confirmation
# ---------------------------------------------------------------------------


def list_imports(
    session: Session, *, limit: int = DEFAULT_HISTORY_PAGE, offset: int = 0
) -> Sequence[ImportFile]:
    """The import history, newest first. `offset` reaches what lies behind the first page."""
    return session.scalars(
        select(ImportFile).order_by(ImportFile.id.desc()).limit(limit).offset(offset)
    ).all()


def get_import(session: Session, import_id: int) -> ImportFile:
    record = session.get(ImportFile, import_id)
    if record is None:
        raise NotFoundError("Riwayat impor tidak ditemukan.")
    return record


def _pending_grid(
    session: Session, settings: Settings, import_id: int
) -> tuple[ImportFile, Path, Grid]:
    record = get_import(session, import_id)
    if record.status != ImportStatus.PENDING:
        raise ConflictError("Impor ini sudah selesai diproses.")
    path = stored_path(settings, record)
    if path is None or not path.is_file():
        raise NotFoundError("Berkas impor tidak ditemukan lagi. Unggah ulang berkasnya.")
    try:
        grid = read_grid(path)
    except ParseError as exc:
        raise InvalidInputError(exc.message) from exc
    return record, path, grid


@dataclass(frozen=True, slots=True)
class MappingPreview:
    import_id: int
    columns: list[str]
    rows: list[list[str]]
    mapping: ColumnMapping | None
    confidence: float
    # The date column holds dates in two orders: this is why the file waits.
    mixed_date_order: bool = False


def preview_import(session: Session, settings: Settings, import_id: int) -> MappingPreview:
    """Column names, a few sample rows, and the guess, for the mapping screen."""
    record, _, grid = _pending_grid(session, settings, import_id)
    blob = record.mapping or {}
    mapping = ColumnMapping.model_validate(blob["mapping"]) if blob.get("mapping") else None
    header_row = mapping.header_row if mapping is not None else find_header_row(grid)
    return MappingPreview(
        import_id=record.id,
        columns=column_names(grid, header_row),
        rows=preview_rows(grid, header_row),
        mapping=mapping,
        confidence=float(blob.get("confidence") or 0.0),
        mixed_date_order=mapping is not None
        and has_mixed_date_order(grid, header_row, mapping.date_column),
    )


def confirm_mapping(
    session: Session,
    settings: Settings,
    import_id: int,
    mapping: ColumnMapping,
    *,
    account_id: int | None = None,
    remember: bool = True,
    ai: AIProvider | None = None,
    today: date | None = None,
) -> ImportFile:
    """Import a waiting file with the columns the user chose, and remember the choice."""
    with _IMPORT_LOCK:
        record, path, grid = _pending_grid(session, settings, import_id)
        _check_account(session, account_id)
        width = max((len(row) for row in grid), default=0)
        if any(column >= width for column in mapping.columns_used()):
            raise InvalidInputError("Kolom yang dipilih tidak ada di berkas ini.")
        parsed = parse_grid(grid, mapping)
        rows = parsed.transactions
        if not rows:
            raise InvalidInputError(
                "Dengan pilihan kolom ini tidak ada transaksi yang terbaca. "
                "Periksa lagi kolom tanggal dan jumlah."
            )
        latest = latest_allowed_date(today or checkins.current_day())
        if all(row.date > latest for row in rows):
            raise InvalidInputError(MSG_ALL_FAR_FUTURE)
        if account_id is None:
            account_id = record.account_id
        signature = header_signature(grid, mapping.header_row)
        record.mapping = _mapping_blob(mapping, 1.0, signature, parsed)
        kept = _drop_far_future(record, rows, today)
        if remember:
            _remember(session, signature, mapping, account_id)
        added, duplicates = insert_new_transactions(
            session, kept, account_id=account_id, import_file_id=record.id
        )
        record.account_id = account_id
        record.row_count = added
        record.duplicate_count = duplicates
        record.status = ImportStatus.PROCESSED
        record.error = None
        session.commit()
        _file_away(settings, record, path)
        _log_processed(record)
        if added:
            _categorize_import(session, record.id, ai)
        _feed_bubu(session, record, today)
        return record


def describe_outcome(outcome: ImportOutcome) -> str:
    """One line for the CLI, in Bahasa Indonesia."""
    record = outcome.import_file
    if outcome.duplicate:
        return f"{record.filename}: sudah pernah diimpor, dilewati."
    if record.status == ImportStatus.PROCESSED:
        line = (
            f"{record.filename}: {record.row_count} transaksi baru, "
            f"{record.duplicate_count} duplikat dilewati."
        )
        skipped = skipped_rows_of(record)
        if skipped:
            line = f"{line} {skipped} baris tidak terbaca."
        future = future_rows_of(record)
        if future:
            line = f"{line} {future} baris bertanggal lebih dari setahun ke depan dilewati."
        return line
    if record.status == ImportStatus.PENDING:
        return f"{record.filename}: kolomnya perlu dikonfirmasi di halaman Impor."
    return f"{record.filename}: gagal. {record.error or ''}".rstrip()
