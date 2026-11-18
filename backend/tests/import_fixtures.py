"""Builders for synthetic statement files.

Everything here is made up and generic: no real bank, app, account, or person.
The layouts are plain tables, not copies of any institution's export.
"""

from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook

from bububook.ai.base import AICategory, AIError, AIItem, AISuggestion
from bububook.parsers.base import RawTransaction

# A plain signed-amount table: 4 rows, one income and three expenses.
SIMPLE_CSV = """Tanggal,Keterangan,Jumlah
01/02/2026,Gaji Contoh,5000000
02/02/2026,Kopi Contoh,-25000
03/02/2026,Belanja Contoh,-150000
04/02/2026,Parkir Contoh,-5000
"""

# The next "statement" of the same source: repeats the last two rows and adds two.
OVERLAP_CSV = """Tanggal,Keterangan,Jumlah
03/02/2026,Belanja Contoh,-150000
04/02/2026,Parkir Contoh,-5000
05/02/2026,Makan Siang Contoh,-40000
06/02/2026,Bonus Contoh,250000
"""

# Semicolons, Indonesian number style, a debit/credit pair, a balance, and a total row.
DEBIT_CREDIT_CSV = """Laporan Contoh;;;;
Periode;Februari 2026;;;
Tanggal;Uraian;Debit;Kredit;Saldo
01/02/2026;Gaji Contoh;;5.000.000,00;5.000.000,00
02/02/2026;Kopi Contoh;25.000,00;;4.975.000,00
13/02/2026;Belanja Contoh;150.500,50;;4.824.499,50
Total;;175.500,50;5.000.000,00;
"""

# All amounts positive and nothing tells income from expense: the user has to decide.
UNSIGNED_CSV = """Tanggal,Keterangan,Jumlah
01/02/2026,Kopi Contoh,25000
02/02/2026,Belanja Contoh,150000
"""

# No header and two number columns: a guess, so it must wait for confirmation.
HEADERLESS_CSV = """2026-02-01,Kopi Contoh,25000,975000
2026-02-02,Belanja Contoh,150000,825000
"""


def write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")
    return path


def write_xlsx(path: Path, rows: list[list[object]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    for row in rows:
        sheet.append(row)
    workbook.save(path)
    workbook.close()
    return path


SIMPLE_XLSX_ROWS: list[list[object]] = [
    ["Tanggal", "Keterangan", "Jumlah"],
    [datetime(2026, 2, 1), "Gaji Contoh", 5000000],
    [datetime(2026, 2, 2), "Kopi Contoh", -25000],
    [date(2026, 2, 3), "Belanja Contoh", -150000.0],
]


def write_pdf(path: Path, lines: list[str]) -> Path:
    """A minimal one-page PDF with the given lines of plain text (no lines: no text)."""
    path.parent.mkdir(parents=True, exist_ok=True)

    def escape(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    commands = " ".join(f"({escape(line)}) Tj T*" for line in lines)
    stream = f"BT /F1 11 Tf 50 780 Td 14 TL {commands} ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += str(number).encode() + b" 0 obj\n" + body + b"\nendobj\n"
    xref_at = len(out)
    out += b"xref\n0 " + str(len(objects) + 1).encode() + b"\n0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        b"trailer\n<< /Size "
        + str(len(objects) + 1).encode()
        + b" /Root 1 0 R >>\nstartxref\n"
        + str(xref_at).encode()
        + b"\n%%EOF\n"
    )
    path.write_bytes(bytes(out))
    return path


PDF_LINES = [
    "Laporan Contoh Februari 2026",
    "Nomor 1234567890123456",
    "01/02/2026 Gaji Contoh 5.000.000",
    "02/02/2026 Kopi Contoh -25.000",
]


class FakeExtractor:
    """Stands in for an AI provider: returns fixed answers and records what it was given.

    `suggest` maps a word in a description to a category id, for the categorization step.
    """

    name = "fake"
    enabled = True

    def __init__(
        self,
        answer: str = '{"transactions": []}',
        *,
        suggest: dict[str, int] | None = None,
        error: AIError | None = None,
    ) -> None:
        self.answer = answer
        self.suggest = suggest or {}
        self.error = error
        # One entry per extraction call: the lines it got.
        self.received: list[list[str]] = []
        self.year_hints: list[int | None] = []
        # One entry per categorization call: the items it got.
        self.batches: list[list[AIItem]] = []

    def extract_transactions(self, lines: Sequence[str], year_hint: int | None = None) -> str:
        self.received.append(list(lines))
        self.year_hints.append(year_hint)
        if self.error is not None:
            raise self.error
        return self.answer

    def categorize(
        self, items: Sequence[AIItem], categories: Sequence[AICategory]
    ) -> list[AISuggestion]:
        self.batches.append(list(items))
        if self.error is not None:
            raise self.error
        found: list[AISuggestion] = []
        for item in items:
            for word, category_id in self.suggest.items():
                if word in item.description.casefold():
                    found.append(AISuggestion(item.id, category_id, None, 0.75))
                    break
        return found


GOOD_EXTRACTOR_ANSWER = (
    '{"transactions": ['
    '{"date": "2026-02-01", "amount": 5000000, "description": "Gaji Contoh"},'
    '{"date": "2026-02-02", "amount": -25000, "description": "Kopi Contoh"}'
    "]}"
)


class FakePlugin:
    """A made-up source-specific parser, to test that plugins are asked first."""

    source_type = "contoh_plugin"

    def __init__(self, marker: str = "PLUGIN-CONTOH") -> None:
        self.marker = marker

    def can_parse(self, path: Path, head_text: str) -> bool:
        return self.marker in head_text

    def parse(self, path: Path) -> list[RawTransaction]:
        return [
            RawTransaction(date=date(2026, 2, 7), amount=-12000, description="Dari Plugin Contoh")
        ]
