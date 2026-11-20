"""PDF path: pull the text out with pdfplumber.

A PDF has no columns to map, so text alone is not enough to import it. A
source-specific plugin can read it; without one, an AI provider may turn the
transaction lines into transactions, which are then checked here and flagged for
review. With neither, the file fails with a clear message.

The AI never gets the statement itself: `candidate_lines` keeps only the lines that
hold a date and an amount, masks the numbers in them, and drops the rest.
"""

import json
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bububook.ai.privacy import Span, mask_statement_line, read_statement_line
from bububook.parsers.base import ParseError, RawTransaction
from bububook.parsers.values import MONTHS, parse_amount

SOURCE_PDF = "pdf_text"
PDF_SUFFIXES = {".pdf"}
MAX_PAGES = 200
MSG_TOO_MANY_PAGES = (
    "PDF ini lebih dari {pages} halaman. Pisahkan menjadi beberapa berkas, "
    "atau unduh mutasi dalam bentuk CSV atau XLSX, lalu impor lagi."
)
# A statement with more transaction lines than this is not sent to an AI provider.
MAX_CANDIDATE_LINES = 4000

# Lines that are about the account, not about one transaction. They are never sent.
_SUMMARY_WORDS = re.compile(
    r"(?i)\b(?:saldo|balance|total|limit\s+kredit|credit\s+limit|pembayaran\s+minimum"
    r"|minimum\s+payment|jatuh\s+tempo|due\s+date|periode|period|halaman|npwp|nik|alamat"
    r"|address|kode\s+pos|nomor\s+rekening|no\.?\s*rek(?:ening)?|account\s+(?:number|no)"
    r"|mutasi\s+(?:debet|debit|kredit)"
    # address words: `RT 01/02` looks like a date, a postal code like an amount
    r"|jl|jln|jalan|rt|rw|kelurahan|kecamatan|kabupaten|provinsi)\b"
)
_YEAR = re.compile(r"(?<![\d*.,/-])(20\d{2})(?![\d*])")

_Row = tuple[str, tuple[Span, ...]]


def mask_numbers(text: str) -> str:
    """Hide account and card numbers, keeping the last 4 digits, before text leaves the app."""
    return mask_statement_line(text)


def _without_running_balance(rows: list[_Row]) -> list[str]:
    """Drop the last number of each line when it is provably a running balance.

    It is one when, line after line, it equals the last number of the line before plus
    or minus another number on the same line. No statement layout is assumed.
    """
    checks = hits = 0
    previous: int | None = None
    for _, amounts in rows:
        values = [abs(parse_amount(span.text) or 0) for span in amounts]
        if len(values) < 2:
            previous = None
            continue
        if previous is not None:
            checks += 1
            step = abs(values[-1] - previous)
            hits += any(abs(step - other) <= 1 for other in values[:-1])
        previous = values[-1]
    if hits < 2 or hits * 10 < checks * 6:
        return [line for line, _ in rows]
    cleaned: list[str] = []
    for line, amounts in rows:
        if len(amounts) >= 2:
            last = amounts[-1]
            line = f"{line[: last.start].rstrip()} {line[last.end :].lstrip()}".strip()
        cleaned.append(line)
    return cleaned


def candidate_lines(text: str) -> list[str]:
    """The only part of a statement an AI provider may see (PRD 8).

    Kept: lines that hold a date and an amount, with account and card numbers masked.
    Left out: everything else (holder name, address, headers), lines about balances,
    totals, limits, or the account itself, and a running balance at the end of a line.
    """
    rows: list[_Row] = []
    for raw in text.splitlines():
        plain = " ".join(raw.split())
        if not plain or _SUMMARY_WORDS.search(plain):
            continue
        # Masking keeps every character in place, so the amount positions fit the text.
        line = read_statement_line(plain)
        if line.has_date and line.amounts:
            rows.append((line.text, line.amounts))
    return _without_running_balance(rows)


def year_hint(text: str) -> int | None:
    """The year the statement mentions most, for lines whose dates have none."""
    years = Counter(_YEAR.findall(text))
    return int(years.most_common(1)[0][0]) if years else None


def extract_pdf_text(path: Path, *, max_pages: int | None = None) -> str:
    """The text of the PDF, page by page, with each table row on one line.

    Raises ParseError when the file cannot be opened, or when it has more than
    `MAX_PAGES` pages: reading only the first pages would leave transactions out
    without a word. `max_pages` asks for the first pages only (a look at the start of
    the file) and never raises for the length. Returns "" for a scanned PDF.
    """
    # Imported here: pdfplumber is slow to load and only this function needs it.
    import pdfplumber

    parts: list[str] = []
    try:
        with pdfplumber.open(path) as pdf:
            if max_pages is None:
                if len(pdf.pages) > MAX_PAGES:
                    raise ParseError(MSG_TOO_MANY_PAGES.format(pages=MAX_PAGES))
                max_pages = MAX_PAGES
            for page in pdf.pages[:max_pages]:
                text = page.extract_text() or ""
                if text.strip():
                    parts.append(text)
                for table in page.extract_tables():
                    for row in table:
                        cells = [" ".join((cell or "").split()) for cell in row]
                        if any(cells):
                            parts.append(" | ".join(cells))
    except ParseError:
        raise
    except Exception as exc:
        # The library's own message may quote the file, so it is not passed on.
        raise ParseError(
            "PDF tidak bisa dibuka. Mungkin berkasnya rusak atau dikunci sandi."
        ) from exc
    return "\n".join(parts)


class PdfTransactionExtractor(Protocol):
    """Turns statement lines into transactions. Implemented by the AI providers.

    `extract_transactions` gets lines from `candidate_lines` (a date and an amount each,
    account numbers masked), at most 50 per call, and returns strict JSON:
    `{"transactions": [{"date": "YYYY-MM-DD", "amount": -25000, "description": "..."}]}`
    with amounts as signed integer rupiah.
    """

    def extract_transactions(self, lines: Sequence[str], year_hint: int | None = None) -> str: ...


class ExtractedTransaction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    date: date
    amount: int = Field(ge=-(10**13), le=10**13)
    description: str = Field(max_length=500)


class ExtractedStatement(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    transactions: list[ExtractedTransaction]


def parse_extracted_json(raw: str) -> list[RawTransaction]:
    """Check an extractor's answer. Anything that is not the agreed JSON is rejected."""
    try:
        statement = ExtractedStatement.model_validate_json(raw)
    except (ValidationError, json.JSONDecodeError) as exc:
        raise ParseError(
            "AI tidak mengembalikan daftar transaksi yang bisa dipakai. Coba lagi, "
            "atau impor versi CSV/XLSX."
        ) from exc
    return [
        RawTransaction(
            date=item.date, amount=item.amount, description=" ".join(item.description.split())
        )
        for item in statement.transactions
        if item.amount != 0
    ]


_ISO_DATE = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$")
_NUMERIC_DATE = re.compile(r"^(\d{1,2})[-/.](\d{1,2})(?:[-/.]\d{2,4})?$")
_DAY_THEN_MONTH_NAME = re.compile(r"^(\d{1,2})[- ]?([^\W\d_]+)")
_MONTH_NAMES = "|".join(sorted(MONTHS, key=len, reverse=True))
# `Feb 1`, `February 01, 2026`: the line reader does not treat this as a date, but a
# line may still carry it next to a date it does read.
_MONTH_NAME_THEN_DAY = re.compile(rf"(?i)(?<![^\W\d_])({_MONTH_NAMES})\.?[ -](\d{{1,2}})(?!\d)")

DayMonth = tuple[int, int]


def _valid(day: int, month: int) -> bool:
    return 1 <= day <= 31 and 1 <= month <= 12


def _day_months_of(text: str) -> set[DayMonth]:
    """Every (day, month) one written date can mean. `03/04` gives both readings."""
    if match := _ISO_DATE.match(text):
        day, month = int(match.group(3)), int(match.group(2))
        return {(day, month)} if _valid(day, month) else set()
    if match := _NUMERIC_DATE.match(text):
        first, second = int(match.group(1)), int(match.group(2))
        return {pair for pair in ((first, second), (second, first)) if _valid(*pair)}
    if match := _DAY_THEN_MONTH_NAME.match(text):
        month_number = MONTHS.get(match.group(2).casefold())
        day = int(match.group(1))
        if month_number is not None and _valid(day, month_number):
            return {(day, month_number)}
    return set()


def day_months_on_line(line: str) -> set[DayMonth]:
    """Every (day, month) that is written on a statement line, in any common form.

    Numeric (`01/02/2026`, `1-2-26`, `01.02.2026`, `2026-02-01`, `01/02`) and with an
    Indonesian or English month name (`1 Februari 2026`, `01-Feb-26`, `Feb 1`). A
    numeric date without a clear order counts both ways, so a correct row is never
    refused for the order alone. Empty when no date could be read.
    """
    found: set[DayMonth] = set()
    rest = list(line)
    for span in read_statement_line(line).dates:
        found |= _day_months_of(span.text)
        # `25-Feb-26` is read above; what is left must not read it again as "Feb 26".
        rest[span.start : span.end] = "#" * (span.end - span.start)
    for match in _MONTH_NAME_THEN_DAY.finditer("".join(rest)):
        day, month_number = int(match.group(2)), MONTHS[match.group(1).casefold()]
        if _valid(day, month_number):
            found.add((day, month_number))
    return found


@dataclass(frozen=True, slots=True)
class LineCheck:
    """What is left of an extractor's answer after it was held against its lines."""

    # Rows whose amount stands on a line, and whose date does too when one can be read.
    rows: list[RawTransaction]
    # Rows left out: the amount is on no line, or no line with it has the date.
    dropped: int
    # Rows kept although the line with their amount has no date that could be read.
    undated: int


def verify_rows(rows: Sequence[RawTransaction], lines: Sequence[str]) -> LineCheck:
    """Hold an extractor's answer against the lines it was given.

    One line is at most one transaction, so an answer with more rows than lines is
    rejected as a whole. A row is kept only when its amount stands on one of the lines
    (to the rupiah, give or take one for rounded decimals) and its day and month stand
    on that same line: an amount the model made up, one that a line told it to write,
    or a real amount moved to another day, is dropped. The year is not compared (many
    statements leave it out). When the line with the amount has no date this code can
    read, the row is kept and counted as `undated`, so the import asks for a review
    instead of losing a real transaction.
    """
    if len(rows) > len(lines):
        raise ParseError(
            "AI mengembalikan lebih banyak transaksi daripada baris yang dikirim. "
            "Coba lagi, atau impor versi CSV/XLSX."
        )
    # amount -> the dates of every line that carries it (an empty set: no date read)
    by_amount: dict[int, list[set[DayMonth]]] = {}
    for line in lines:
        dates = day_months_on_line(line)
        for span in read_statement_line(line).amounts:
            value = abs(parse_amount(span.text) or 0)
            for near in (value - 1, value, value + 1):
                if near > 0:
                    by_amount.setdefault(near, []).append(dates)
    kept: list[RawTransaction] = []
    undated = 0
    for row in rows:
        dates_of_lines = by_amount.get(abs(row.amount))
        if not dates_of_lines:
            continue
        if any((row.date.day, row.date.month) in dates for dates in dates_of_lines):
            kept.append(row)
        elif any(not dates for dates in dates_of_lines):
            kept.append(row)
            undated += 1
    return LineCheck(rows=kept, dropped=len(rows) - len(kept), undated=undated)


def check_against_lines(
    rows: Sequence[RawTransaction], lines: Sequence[str]
) -> list[RawTransaction]:
    """The rows of an answer that `verify_rows` keeps."""
    return verify_rows(rows, lines).rows
