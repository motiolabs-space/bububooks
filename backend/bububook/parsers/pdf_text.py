"""PDF path: pull the text out with pdfplumber.

A PDF has no columns to map, so text alone is not enough to import it. A
source-specific plugin can read it; without one, an AI extractor (wired in the
categorization phase) may turn the text into transactions, which are then checked
here and flagged for review. With neither, the file fails with a clear message.
"""

import json
import re
from datetime import date
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bububook.parsers.base import ParseError, RawTransaction

SOURCE_PDF = "pdf_text"
PDF_SUFFIXES = {".pdf"}
MAX_PAGES = 200

# Ten digits or more in a row, or a card number in groups of four.
_LONG_NUMBER = re.compile(r"\b\d{4}[ -]\d{4}[ -]\d{4}[ -]\d{4}\b|\d{10,}")


def mask_numbers(text: str) -> str:
    """Hide account and card numbers, keeping the last 4 digits, before text leaves the app."""

    def mask(match: re.Match[str]) -> str:
        value = match.group(0)
        to_hide = sum(char.isdigit() for char in value) - 4
        masked: list[str] = []
        for char in value:
            if char.isdigit() and to_hide > 0:
                masked.append("*")
                to_hide -= 1
            else:
                masked.append(char)
        return "".join(masked)

    return _LONG_NUMBER.sub(mask, text)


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
    """Turns statement text into transactions. Implemented by the AI providers.

    `extract_transactions` gets text with account numbers already masked and returns
    strict JSON: `{"transactions": [{"date": "YYYY-MM-DD", "amount": -25000,
    "description": "..."}]}` with amounts as signed integer rupiah.
    """

    def extract_transactions(self, text: str) -> str: ...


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
