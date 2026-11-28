"""Generic importer for CSV and XLSX files of any source.

It reads the file into a grid of cells, guesses which columns hold the date, the
description, and the amount (one column, or a debit and credit pair), and says how
sure it is. A low-confidence guess is not imported: the user confirms the columns
first, and the confirmed mapping is remembered for files with the same header.

Nothing here knows a bank or an app. Source-specific parsers live in `plugins/`.
"""

import csv
import hashlib
import io
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from bububook.parsers.base import ParseError, RawTransaction
from bububook.parsers.values import (
    Cell,
    cell_text,
    detect_decimal_style,
    has_direction_mark,
    is_blank,
    numeric_date_parts,
    parse_amount,
    parse_date,
)

SOURCE_CSV = "generic_csv"
SOURCE_XLSX = "generic_xlsx"

CSV_SUFFIXES = {".csv", ".tsv", ".txt"}
XLSX_SUFFIXES = {".xlsx", ".xlsm"}
MSG_XLSX_UNREADABLE = (
    "Berkas Excel tidak bisa dibuka. Pastikan berkasnya .xlsx dan tidak dikunci sandi."
)

# The largest table that is read. A statement is a few thousand rows; a file beyond these
# numbers is refused before it fills the memory (a small zipped XLSX can expand to
# gigabytes, and a 25 MB CSV can hold millions of short lines).
MAX_GRID_ROWS = 200_000
MAX_GRID_COLUMNS = 200
# Empty and styled cells of a spreadsheet are walked too, so they are counted as well.
MAX_GRID_CELLS = MAX_GRID_ROWS * 50
MSG_TOO_MANY_ROWS = (
    "Berkas ini terlalu panjang: lebih dari 200.000 baris. "
    "Bagi menjadi beberapa berkas yang lebih kecil, lalu impor satu per satu."
)
MSG_TOO_MANY_COLUMNS = (
    "Berkas ini terlalu lebar: lebih dari 200 kolom. "
    "Hapus kolom yang tidak diperlukan, lalu coba lagi."
)

# A guess at or above this is imported without asking.
CONFIDENT = 0.8
# A date column that proves both orders (day first and month first) is never trusted.
MIXED_DATE_ORDER_CONFIDENCE = 0.5
MAX_DESCRIPTION_LENGTH = 500
MAX_COLUMN_INDEX = 199
HEADER_SEARCH_ROWS = 30
SAMPLE_ROWS = 300
PREVIEW_ROWS = 5
FOOTER_CELLS = 2
DELIMITERS = (",", ";", "\t", "|")

Grid = list[list[Cell]]

# Words that name a column, in Bahasa Indonesia and English. Generic, not tied to a source.
DATE_WORDS = (
    "tanggal",
    "tgl",
    "date",
    "waktu",
    "time",
)
DESCRIPTION_WORDS = (
    "keterangan",
    "deskripsi",
    "description",
    "uraian",
    "rincian",
    "remark",
    "remarks",
    "berita",
    "catatan",
    "note",
    "notes",
    "memo",
    "detail",
    "details",
    "narasi",
    "narration",
)
AMOUNT_WORDS = ("jumlah", "nominal", "amount", "nilai", "mutasi", "total")
DEBIT_WORDS = ("debit", "debet", "keluar", "pengeluaran", "withdrawal", "withdrawals", "db")
CREDIT_WORDS = ("kredit", "credit", "masuk", "pemasukan", "deposit", "deposits", "cr")
BALANCE_WORDS = ("saldo", "balance")
# Values of a column that only says which way the money went.
DIRECTION_OUT = {"db", "dr", "d", "debit", "debet", "keluar", "out"}
DIRECTION_IN = {"cr", "kr", "k", "c", "credit", "kredit", "masuk", "in"}

_NOT_WORD = re.compile(r"[^0-9a-z]+")


class ColumnMapping(BaseModel):
    """Which columns of a CSV/XLSX grid hold what. Column numbers start at 0."""

    model_config = ConfigDict(extra="forbid")

    # Row number of the header; rows up to and including it are not data. None: no header.
    header_row: int | None = Field(default=None, ge=0, le=10_000)
    date_column: int = Field(ge=0, le=MAX_COLUMN_INDEX)
    description_column: int = Field(ge=0, le=MAX_COLUMN_INDEX)
    # Either one signed amount column, or a debit and/or credit column.
    amount_column: int | None = Field(default=None, ge=0, le=MAX_COLUMN_INDEX)
    debit_column: int | None = Field(default=None, ge=0, le=MAX_COLUMN_INDEX)
    credit_column: int | None = Field(default=None, ge=0, le=MAX_COLUMN_INDEX)
    # Optional column with DB/CR style values that gives the amount its sign.
    direction_column: int | None = Field(default=None, ge=0, le=MAX_COLUMN_INDEX)
    # 03/04/2026 is 3 April when true, 4 March when false.
    day_first: bool = True
    # Flip the sign, for statements that list spending as positive numbers.
    negate_amount: bool = False

    @model_validator(mode="after")
    def _check_columns(self) -> Self:
        has_pair = self.debit_column is not None or self.credit_column is not None
        if self.amount_column is None and not has_pair:
            raise ValueError("Pilih kolom jumlah, atau kolom debit dan kredit.")
        if self.amount_column is not None and has_pair:
            raise ValueError("Pilih kolom jumlah saja, atau kolom debit dan kredit saja.")
        used = [
            column
            for column in (
                self.date_column,
                self.description_column,
                self.amount_column,
                self.debit_column,
                self.credit_column,
                self.direction_column,
            )
            if column is not None
        ]
        if len(used) != len(set(used)):
            raise ValueError("Satu kolom hanya boleh dipakai untuk satu isian.")
        return self

    def columns_used(self) -> list[int]:
        return [
            column
            for column in (
                self.date_column,
                self.description_column,
                self.amount_column,
                self.debit_column,
                self.credit_column,
                self.direction_column,
            )
            if column is not None
        ]


@dataclass(frozen=True, slots=True)
class Detection:
    """The best guess for a grid. `mapping` is None when a needed column was not found."""

    mapping: ColumnMapping | None
    confidence: float
    signature: str | None


@dataclass(slots=True)
class ParsedTable:
    transactions: list[RawTransaction] = field(default_factory=list)
    # Non-empty data rows that had no readable date or amount (totals, notes, and so on).
    skipped_rows: int = 0
    # The two reasons, which add up to `skipped_rows`: no readable date (also a date in
    # the other order than the mapping says), and a date but no amount (or an amount of 0).
    skipped_dates: int = 0
    skipped_amounts: int = 0


# ---------------------------------------------------------------------------
# Reading files into a grid
# ---------------------------------------------------------------------------


def decode_text(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _sniff_delimiter(text: str) -> str:
    """Pick the delimiter that splits the most lines into the same number of fields."""
    lines = [line for line in text.splitlines() if line.strip()][:60]
    best, best_score = ",", (0, 0)
    for delimiter in DELIMITERS:
        widths = [len(row) for row in csv.reader(lines, delimiter=delimiter)]
        counts = Counter(width for width in widths if width > 1)
        if not counts:
            continue
        width, line_count = max(counts.items(), key=lambda item: (item[1], item[0]))
        if (line_count, width) > best_score:
            best, best_score = delimiter, (line_count, width)
    return best


def read_csv_grid(path: Path) -> Grid:
    text = decode_text(path.read_bytes())
    if "\x00" in text:
        raise ParseError("Berkas ini bukan teks CSV yang bisa dibaca.")
    delimiter = _sniff_delimiter(text)
    grid: Grid = []
    try:
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter):
            if len(grid) >= MAX_GRID_ROWS:
                raise ParseError(MSG_TOO_MANY_ROWS)
            if len(row) > MAX_GRID_COLUMNS:
                raise ParseError(MSG_TOO_MANY_COLUMNS)
            grid.append([*row])
    except csv.Error as exc:
        raise ParseError("Berkas CSV tidak bisa dibaca. Coba simpan ulang sebagai CSV.") from exc
    return grid


def _plain_cell(value: Any) -> Cell:
    """Turn a spreadsheet value into a plain Python cell."""
    if value is None:
        return None
    if isinstance(value, float) and value != value:  # NaN marks an empty cell
        return None
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, str | int | float | datetime | date):
        return value
    return str(value)


# Cell texts that count as "no value". The first reader of this module was
# `pandas.read_excel`, which treats exactly these strings as empty; the list is kept so
# that a file gives the same transactions as before.
_EMPTY_TEXTS = frozenset(
    {
        "",
        "#N/A",
        "#N/A N/A",
        "#NA",
        "-1.#IND",
        "-1.#QNAN",
        "-NaN",
        "-nan",
        "1.#IND",
        "1.#QNAN",
        "<NA>",
        "N/A",
        "NA",
        "NULL",
        "NaN",
        "None",
        "n/a",
        "nan",
        "null",
    }
)


def _xlsx_cell(cell: Any) -> Cell:
    value = cell.value
    if value is None or cell.data_type == "e":  # an empty cell, or an error such as #DIV/0!
        return None
    if cell.data_type == "n":
        # 5000000.0 is the whole number 5000000; 12.5 stays a float.
        whole = int(value)
        return whole if whole == value else float(value)
    if isinstance(value, str) and value in _EMPTY_TEXTS:
        return None
    return _plain_cell(value)


def warm_up() -> None:
    """Load the spreadsheet library ahead of the first XLSX import.

    Importing openpyxl takes about a second; the app does it on a background thread at
    start so that the first upload does not wait for it.
    """
    import openpyxl  # noqa: F401


def read_xlsx_grid(path: Path) -> Grid:
    """The first sheet as rows of plain cells, with the cached values of formulas.

    Read with openpyxl in read-only mode: rows are streamed and styles are not loaded.
    (pandas gave the same grid but took two to six seconds to import on first use,
    which made a two-row file slow.) Empty rows and columns at the end are dropped and
    every row is as wide as the widest one.
    """
    # Imported here: only this function needs it, and `warm_up` loads it at start.
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    except Exception as exc:
        raise ParseError(MSG_XLSX_UNREADABLE) from exc
    try:
        sheet = workbook.worksheets[0]
        # The size a file claims for its sheet can be wrong: count the real cells.
        sheet.reset_dimensions()
        rows: Grid = []
        empty_rows_waiting = 0
        cells_seen = 0
        for cells in sheet.rows:
            cells_seen += len(cells)
            if cells_seen > MAX_GRID_CELLS:
                raise ParseError(MSG_TOO_MANY_ROWS)
            row = [_xlsx_cell(cell) for cell in cells]
            while row and row[-1] is None:
                row.pop()
            if not row:
                # Kept only when data follows, so empty rows at the end cost nothing.
                empty_rows_waiting += 1
                continue
            if len(row) > MAX_GRID_COLUMNS:
                raise ParseError(MSG_TOO_MANY_COLUMNS)
            if len(rows) + empty_rows_waiting >= MAX_GRID_ROWS:
                raise ParseError(MSG_TOO_MANY_ROWS)
            rows.extend([] for _ in range(empty_rows_waiting))
            empty_rows_waiting = 0
            rows.append(row)
    except ParseError:
        raise
    except Exception as exc:
        raise ParseError(MSG_XLSX_UNREADABLE) from exc
    finally:
        # Read-only mode keeps the file open, and an open file cannot be moved on Windows.
        workbook.close()
    width = max((len(row) for row in rows), default=0)
    return [row + [None] * (width - len(row)) for row in rows]


def read_grid(path: Path) -> Grid:
    suffix = path.suffix.lower()
    if suffix in XLSX_SUFFIXES:
        return read_xlsx_grid(path)
    if suffix in CSV_SUFFIXES:
        return read_csv_grid(path)
    raise ParseError("Jenis berkas ini belum didukung. Gunakan CSV, XLSX, atau PDF.")


def source_type_for(path: Path) -> str:
    return SOURCE_XLSX if path.suffix.lower() in XLSX_SUFFIXES else SOURCE_CSV


# ---------------------------------------------------------------------------
# Guessing the columns
# ---------------------------------------------------------------------------


def _words(cell: Cell) -> str:
    return _NOT_WORD.sub(" ", cell_text(cell).casefold()).strip()


def _matches(header: str, words: tuple[str, ...]) -> bool:
    """True when the header is one of the words or contains one as a whole word."""
    if not header:
        return False
    tokens = header.split()
    return any(word in tokens for word in words)


def _role_of(header: str) -> str | None:
    """The role a header text names. Checked from the most specific to the least."""
    if _matches(header, BALANCE_WORDS):
        return "balance"
    if _matches(header, DEBIT_WORDS):
        return "debit"
    if _matches(header, CREDIT_WORDS):
        return "credit"
    if _matches(header, DATE_WORDS):
        return "date"
    if _matches(header, AMOUNT_WORDS):
        return "amount"
    if _matches(header, DESCRIPTION_WORDS):
        return "description"
    return None


def find_header_row(grid: Grid) -> int | None:
    """The row whose cells name the most columns. None when no row looks like a header."""
    best_row, best_count = None, 1
    for index, row in enumerate(grid[:HEADER_SEARCH_ROWS]):
        roles = {_role_of(_words(cell)) for cell in row if isinstance(cell, str)}
        roles.discard(None)
        # A header holds names only. A row with a date or an amount in it is data, even
        # when two of its cells read like column names (a description "debit", a `CR`).
        if len(roles) > best_count and any(_is_value(cell) for cell in row):
            continue
        # A header names at least two different things (for example a date and an amount).
        if len(roles) > best_count:
            best_row, best_count = index, len(roles)
    return best_row


def _is_value(cell: Cell) -> bool:
    if is_blank(cell):
        return False
    return (
        parse_date(cell) is not None
        or parse_date(cell, day_first=False) is not None
        or parse_amount(cell) is not None
    )


def data_rows(grid: Grid, header_row: int | None) -> Grid:
    start = 0 if header_row is None else header_row + 1
    return [row for row in grid[start:] if any(not is_blank(cell) for cell in row)]


def _cell(row: list[Cell], column: int | None) -> Cell:
    if column is None or column >= len(row):
        return None
    return row[column]


@dataclass(slots=True)
class _ColumnStats:
    filled: int = 0
    dates: int = 0
    amounts: int = 0
    negatives: int = 0
    marks: int = 0
    directions: int = 0
    text_length: int = 0
    texts: int = 0
    day_first_proof: int = 0
    month_first_proof: int = 0

    def ratio(self, count: int) -> float:
        return count / self.filled if self.filled else 0.0


def _column_stats(rows: Grid, width: int) -> list[_ColumnStats]:
    stats = [_ColumnStats() for _ in range(width)]
    for row in rows[:SAMPLE_ROWS]:
        for column in range(width):
            cell = _cell(row, column)
            if is_blank(cell):
                continue
            stat = stats[column]
            stat.filled += 1
            if parse_date(cell) is not None or parse_date(cell, day_first=False) is not None:
                stat.dates += 1
                if parts := numeric_date_parts(cell):
                    stat.day_first_proof += parts[0] > 12
                    stat.month_first_proof += parts[1] > 12
                continue
            amount = parse_amount(cell)
            if amount is not None:
                stat.amounts += 1
                stat.negatives += amount < 0
                stat.marks += has_direction_mark(cell)
                continue
            text = cell_text(cell)
            if text.casefold() in DIRECTION_OUT | DIRECTION_IN:
                stat.directions += 1
            stat.texts += 1
            stat.text_length += len(text)
    return stats


def header_signature(grid: Grid, header_row: int | None) -> str | None:
    """Identifies "the same kind of file": a hash of the header names. None without a header."""
    if header_row is None or header_row >= len(grid):
        return None
    names = "|".join(_words(cell) for cell in grid[header_row])
    return hashlib.sha256(names.encode("utf-8")).hexdigest()[:32]


def detect_columns(grid: Grid) -> Detection:
    """Guess the mapping of a grid and how much the guess can be trusted (0 to 1)."""
    header_row = find_header_row(grid)
    signature = header_signature(grid, header_row)
    rows = data_rows(grid, header_row)
    width = max((len(row) for row in grid), default=0)
    if not rows or width == 0:
        return Detection(mapping=None, confidence=0.0, signature=signature)
    width = min(width, MAX_COLUMN_INDEX + 1)
    stats = _column_stats(rows, width)
    header = grid[header_row] if header_row is not None else []
    roles = [_role_of(_words(_cell(header, column))) for column in range(width)]
    taken: set[int] = set()
    confidence = 1.0

    def named(role: str) -> list[int]:
        return [column for column in range(width) if roles[column] == role]

    # Date: the column that reads as dates; a matching header name breaks ties.
    date_candidates = [
        column for column in range(width) if stats[column].ratio(stats[column].dates) >= 0.5
    ]
    if not date_candidates:
        return Detection(mapping=None, confidence=0.0, signature=signature)
    date_column = max(
        date_candidates,
        key=lambda column: (
            roles[column] == "date",
            stats[column].ratio(stats[column].dates),
            -column,
        ),
    )
    taken.add(date_column)
    # A statement often ends with a total or a note under the date column: allow two such cells.
    date_stat = stats[date_column]
    confidence = min(confidence, date_stat.dates / max(date_stat.filled - FOOTER_CELLS, 1))
    if header_row is not None and roles[date_column] != "date":
        confidence *= 0.9
    if date_stat.day_first_proof > 0 and date_stat.month_first_proof > 0:
        # Some rows can only be day first and others only month first. Whichever order
        # is taken, the other rows would be left out: the user must look at this file.
        confidence = min(confidence, MIXED_DATE_ORDER_CONFIDENCE)

    def numeric(column: int) -> bool:
        stat = stats[column]
        return stat.filled > 0 and stat.ratio(stat.amounts) >= 0.5

    # Amount: a debit/credit pair named in the header, else one amount column.
    amount_column: int | None = None
    debit_column = next((c for c in named("debit") if c not in taken), None)
    credit_column = next((c for c in named("credit") if c not in taken), None)
    # A named column may be empty in a short file; it must not hold text, though.
    for column in (debit_column, credit_column):
        if column is not None and stats[column].filled and not numeric(column):
            debit_column = credit_column = None
            break
    sign_known = True
    if debit_column is not None or credit_column is not None:
        for column in (debit_column, credit_column):
            if column is not None:
                taken.add(column)
                if stats[column].filled:
                    confidence = min(confidence, stats[column].ratio(stats[column].amounts))
        if debit_column is None or credit_column is None:
            # Half a pair is unusual: let the user look at it.
            confidence *= 0.7
    else:
        candidates = [
            column
            for column in range(width)
            if column not in taken and roles[column] != "balance" and numeric(column)
        ]
        named_amounts = [column for column in candidates if roles[column] == "amount"]
        if named_amounts:
            amount_column = named_amounts[0]
        elif candidates:
            amount_column = candidates[0]
            # Not named by a header: fine when it is the only number column, a guess otherwise.
            confidence *= 0.9 if len(candidates) == 1 else 0.6
        else:
            return Detection(mapping=None, confidence=0.0, signature=signature)
        taken.add(amount_column)
        stat = stats[amount_column]
        confidence = min(confidence, stat.ratio(stat.amounts))
        sign_known = stat.negatives > 0 or stat.marks > 0

    # Direction: a column that holds nothing but DB/CR style values.
    direction_column = next(
        (
            column
            for column in range(width)
            if column not in taken
            and stats[column].filled > 0
            and stats[column].directions == stats[column].filled
        ),
        None,
    )
    if direction_column is not None:
        taken.add(direction_column)
        sign_known = True
    if not sign_known:
        # Every amount is positive and nothing says which are expenses: the user must decide.
        confidence = min(confidence, 0.5)

    # Description: the column named so, else the one with the most text.
    free = [column for column in range(width) if column not in taken and stats[column].texts > 0]
    named_descriptions = [column for column in free if roles[column] == "description"]
    if named_descriptions:
        description_column = named_descriptions[0]
    elif free:
        description_column = max(free, key=lambda column: (stats[column].text_length, -column))
        if header_row is not None:
            confidence *= 0.9
    else:
        return Detection(mapping=None, confidence=0.0, signature=signature)

    mapping = ColumnMapping(
        header_row=header_row,
        date_column=date_column,
        description_column=description_column,
        amount_column=amount_column,
        debit_column=debit_column,
        credit_column=credit_column,
        direction_column=direction_column,
        # Indonesian statements write the day first; only clear proof switches it.
        day_first=not (date_stat.month_first_proof > 0 and date_stat.day_first_proof == 0),
    )
    return Detection(mapping=mapping, confidence=round(confidence, 3), signature=signature)


# ---------------------------------------------------------------------------
# Reading transactions with a mapping
# ---------------------------------------------------------------------------


def parse_grid(grid: Grid, mapping: ColumnMapping) -> ParsedTable:
    """Read every data row with the given mapping. Rows without a date or amount are skipped."""
    rows = data_rows(grid, mapping.header_row)
    result = ParsedTable()
    styles = {
        column: detect_decimal_style([_cell(row, column) for row in rows])
        for column in (mapping.amount_column, mapping.debit_column, mapping.credit_column)
        if column is not None
    }

    def money(row: list[Cell], column: int | None) -> int | None:
        if column is None:
            return None
        return parse_amount(_cell(row, column), style=styles[column])

    for row in rows:
        when = parse_date(_cell(row, mapping.date_column), day_first=mapping.day_first)
        if when is None:
            result.skipped_rows += 1
            result.skipped_dates += 1
            continue
        if mapping.amount_column is not None:
            amount = money(row, mapping.amount_column)
        else:
            debit = money(row, mapping.debit_column)
            credit = money(row, mapping.credit_column)
            amount = (
                None if debit is None and credit is None else abs(credit or 0) - abs(debit or 0)
            )
        if amount is None:
            result.skipped_rows += 1
            result.skipped_amounts += 1
            continue
        sign_from_direction = False
        if mapping.direction_column is not None:
            direction = cell_text(_cell(row, mapping.direction_column)).casefold()
            if direction in DIRECTION_OUT:
                amount = -abs(amount)
                sign_from_direction = True
            elif direction in DIRECTION_IN:
                amount = abs(amount)
                sign_from_direction = True
        # The direction column already says which way the money went; turning the sign
        # once more would make every expense an income.
        if mapping.negate_amount and not sign_from_direction:
            amount = -amount
        if amount == 0:
            result.skipped_rows += 1
            result.skipped_amounts += 1
            continue
        description = cell_text(_cell(row, mapping.description_column))[:MAX_DESCRIPTION_LENGTH]
        result.transactions.append(
            RawTransaction(date=when, amount=amount, description=description)
        )
    return result


def has_mixed_date_order(grid: Grid, header_row: int | None, date_column: int) -> bool:
    """True when some dates can only be day first and others only month first.

    Whichever order is chosen, the rows written the other way are left out: the mapping
    screen says so before the user confirms.
    """
    day_first = month_first = False
    for row in data_rows(grid, header_row):
        if parts := numeric_date_parts(_cell(row, date_column)):
            day_first = day_first or parts[0] > 12
            month_first = month_first or parts[1] > 12
            if day_first and month_first:
                return True
    return False


def mapping_fits(grid: Grid, mapping: ColumnMapping) -> bool:
    """True when a remembered mapping still reads this file well."""
    width = max((len(row) for row in grid), default=0)
    if any(column >= width for column in mapping.columns_used()):
        return False
    if mapping.header_row is not None and mapping.header_row >= len(grid):
        return False
    parsed = parse_grid(grid, mapping)
    total = len(parsed.transactions) + parsed.skipped_rows
    return bool(parsed.transactions) and len(parsed.transactions) >= 0.8 * total


# ---------------------------------------------------------------------------
# Preview for the mapping screen
# ---------------------------------------------------------------------------


def column_names(grid: Grid, header_row: int | None) -> list[str]:
    width = min(max((len(row) for row in grid), default=0), MAX_COLUMN_INDEX + 1)
    header = grid[header_row] if header_row is not None and header_row < len(grid) else []
    return [cell_text(_cell(header, column)) or f"Kolom {column + 1}" for column in range(width)]


def preview_rows(grid: Grid, header_row: int | None, limit: int = PREVIEW_ROWS) -> list[list[str]]:
    width = min(max((len(row) for row in grid), default=0), MAX_COLUMN_INDEX + 1)
    return [
        [cell_text(_cell(row, column)) for column in range(width)]
        for row in data_rows(grid, header_row)[:limit]
    ]
