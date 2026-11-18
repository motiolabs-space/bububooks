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
from datetime import date
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bububook.ai.privacy import blank_statement_numbers, mask_statement_line
from bububook.parsers.base import ParseError, RawTransaction
from bububook.parsers.values import MONTHS, parse_amount

SOURCE_PDF = "pdf_text"
PDF_SUFFIXES = {".pdf"}
MAX_PAGES = 200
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
_MONTH_NAMES = "|".join(sorted(MONTHS, key=len, reverse=True))
_DATE_IN_LINE = re.compile(
    r"(?i)(?<![\w/.*-])(?:"
    r"\d{4}[-/]\d{1,2}[-/]\d{1,2}"
    r"|(?P<a>\d{1,2})[-/](?P<b>\d{1,2})(?:[-/](?:\d{4}|\d{2}))?"
    r"|(?P<c>\d{1,2})\.(?P<d>\d{1,2})\.(?:\d{4}|\d{2})"
    rf"|\d{{1,2}}[- ]?(?:{_MONTH_NAMES})\.?(?:[- ,]+(?:\d{{4}}|\d{{2}}))?"
    r")(?![\w/*-])"
)
_AMOUNT_IN_LINE = re.compile(
    r"(?<![\w*.,/])(?:\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d{4,9}(?:[.,]\d{1,2})?)"
    r"(?![\w*/]|[.,]\d)"
)
_YEAR = re.compile(r"(?<![\d*.,/-])(20\d{2})(?![\d*])")

_Row = tuple[str, list[re.Match[str]]]


def mask_numbers(text: str) -> str:
    """Hide account and card numbers, keeping the last 4 digits, before text leaves the app."""
    return mask_statement_line(text)


def _is_day_and_month(first: str, second: str) -> bool:
    one, two = int(first), int(second)
    return (1 <= one <= 31 and 1 <= two <= 12) or (1 <= one <= 12 and 1 <= two <= 31)


def _blank_dates(line: str) -> tuple[str, bool]:
    """The line with every date turned into spaces (positions stay), and whether it had one."""
    found = False

    def blank(match: re.Match[str]) -> str:
        nonlocal found
        first = match.group("a") or match.group("c")
        second = match.group("b") or match.group("d")
        if first and second and not _is_day_and_month(first, second):
            return match.group(0)
        found = True
        return " " * len(match.group(0))

    return _DATE_IN_LINE.sub(blank, line), found


def _without_running_balance(rows: list[_Row]) -> list[str]:
    """Drop the last number of each line when it is provably a running balance.

    It is one when, line after line, it equals the last number of the line before plus
    or minus another number on the same line. No statement layout is assumed.
    """
    checks = hits = 0
    previous: int | None = None
    for _, amounts in rows:
        values = [abs(parse_amount(match.group(0)) or 0) for match in amounts]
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
            line = f"{line[: last.start()].rstrip()} {line[last.end() :].lstrip()}".strip()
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
        # Masking keeps every character in place, so positions found below fit `line`.
        line = mask_numbers(plain)
        without_dates, has_date = _blank_dates(blank_statement_numbers(plain))
        if not has_date:
            continue
        amounts = list(_AMOUNT_IN_LINE.finditer(without_dates))
        if amounts:
            rows.append((line, amounts))
    return _without_running_balance(rows)


def year_hint(text: str) -> int | None:
    """The year the statement mentions most, for lines whose dates have none."""
    years = Counter(_YEAR.findall(text))
    return int(years.most_common(1)[0][0]) if years else None


def extract_pdf_text(path: Path, *, max_pages: int = MAX_PAGES) -> str:
    """The text of the PDF, page by page, with each table row on one line.

    Raises ParseError when the file cannot be opened. Returns "" for a scanned PDF.
    """
    # Imported here: pdfplumber is slow to load and only this function needs it.
    import pdfplumber

    parts: list[str] = []
    try:
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages[:max_pages]:
                text = page.extract_text() or ""
                if text.strip():
                    parts.append(text)
                for table in page.extract_tables():
                    for row in table:
                        cells = [" ".join((cell or "").split()) for cell in row]
                        if any(cells):
                            parts.append(" | ".join(cells))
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
