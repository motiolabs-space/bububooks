"""PDF text extraction, number masking, and the plugin registry."""

from datetime import date
from pathlib import Path

import pytest

from bububook.parsers.base import ParseError, RawTransaction, StatementParser
from bububook.parsers.pdf_text import (
    candidate_lines,
    extract_pdf_text,
    mask_numbers,
    parse_extracted_json,
    year_hint,
)
from bububook.parsers.registry import file_kind, find_plugin, read_head_text
from tests.import_fixtures import (
    GOOD_EXTRACTOR_ANSWER,
    PDF_LINES,
    SIMPLE_CSV,
    SIMPLE_XLSX_ROWS,
    FakePlugin,
    write_pdf,
    write_text,
    write_xlsx,
)


def test_extract_pdf_text_returns_the_lines(tmp_path: Path) -> None:
    text = extract_pdf_text(write_pdf(tmp_path / "laporan.pdf", PDF_LINES))
    assert text.splitlines() == PDF_LINES


def test_extract_pdf_text_of_a_page_without_text(tmp_path: Path) -> None:
    assert extract_pdf_text(write_pdf(tmp_path / "pindai.pdf", [])) == ""


def test_extract_pdf_text_of_a_broken_file(tmp_path: Path) -> None:
    broken = tmp_path / "rusak.pdf"
    broken.write_bytes(b"not a pdf at all")
    with pytest.raises(ParseError) as excinfo:
        extract_pdf_text(broken)
    assert "not a pdf" not in excinfo.value.message


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Rek 1234567890", "Rek ******7890"),
        ("Kartu 1234 5678 9012 3456", "Kartu **** **** **** 3456"),
        ("Kartu 1234-5678-9012-3456.", "Kartu ****-****-****-3456."),
        ("02/02/2026 Kopi Contoh -25.000", "02/02/2026 Kopi Contoh -25.000"),
        ("2026-02-02 jumlah 1250000", "2026-02-02 jumlah 1250000"),
        ("", ""),
    ],
)
def test_mask_numbers_keeps_the_last_four_digits(text: str, expected: str) -> None:
    assert mask_numbers(text) == expected


def test_parse_extracted_json() -> None:
    assert parse_extracted_json(GOOD_EXTRACTOR_ANSWER) == [
        RawTransaction(date(2026, 2, 1), 5_000_000, "Gaji Contoh"),
        RawTransaction(date(2026, 2, 2), -25_000, "Kopi Contoh"),
    ]
    zero = '{"transactions": [{"date": "2026-02-01", "amount": 0, "description": "Nol"}]}'
    assert parse_extracted_json(zero) == []
    for bad in ("", "[]", '{"rows": []}', '{"transactions": [{"date": "2026-02-01"}]}'):
        with pytest.raises(ParseError):
            parse_extracted_json(bad)


def test_file_kind() -> None:
    assert file_kind(Path("a.CSV")) == "csv"
    assert file_kind(Path("a.txt")) == "csv"
    assert file_kind(Path("a.xlsx")) == "xlsx"
    assert file_kind(Path("a.PDF")) == "pdf"
    assert file_kind(Path("a.xls")) is None
    assert file_kind(Path("a")) is None


def test_read_head_text_for_each_kind(tmp_path: Path) -> None:
    assert read_head_text(write_text(tmp_path / "a.csv", SIMPLE_CSV)).startswith("Tanggal,")
    assert "Gaji Contoh" in read_head_text(write_xlsx(tmp_path / "a.xlsx", SIMPLE_XLSX_ROWS))
    assert "Laporan Contoh" in read_head_text(write_pdf(tmp_path / "a.pdf", PDF_LINES))
    broken = tmp_path / "rusak.pdf"
    broken.write_bytes(b"x")
    assert read_head_text(broken) == ""
    assert read_head_text(write_text(tmp_path / "a.json", "{}")) == ""


class _BrokenPlugin:
    source_type = "rusak"

    def can_parse(self, path: Path, head_text: str) -> bool:
        raise RuntimeError("boom")

    def parse(self, path: Path) -> list[RawTransaction]:
        return []


def test_find_plugin_skips_a_broken_plugin(tmp_path: Path) -> None:
    good = FakePlugin()
    plugins: list[StatementParser] = [_BrokenPlugin(), good]
    assert isinstance(good, StatementParser)
    assert find_plugin(tmp_path / "a.csv", "PLUGIN-CONTOH ...", plugins) is good
    assert find_plugin(tmp_path / "a.csv", "lainnya", plugins) is None


# --- what an AI provider may see of a statement -------------------------------------------

STATEMENT = """BANK CONTOH
Budi Contoh
Jl. Mawar No. 12 RT 01/02 Jakarta 12345
No. Rekening 1234567890 Periode 01/02/2026 - 28/02/2026
Saldo Awal 01/02/2026 10.000.000
01/02/2026 Gaji Contoh 5.000.000 15.000.000
02/02/2026 Kopi Contoh 25.000 DB 14.975.000
03/02 TRSF 123-456-7890 BUDI 100.000,00 14.875.000
4 Feb 2026 Belanja -50.000 14.825.000
05-02-26 Parkir 5000 14.820.000
Total 01/02/2026 5.000.000 180.000
Dicetak 12.50 lembar 1234
Saldo Akhir 28/02/2026 14.820.000
"""


def test_candidate_lines_keep_transaction_lines_only() -> None:
    lines = candidate_lines(STATEMENT)
    assert lines == [
        "01/02/2026 Gaji Contoh 5.000.000",
        "02/02/2026 Kopi Contoh 25.000 DB",
        "03/02 TRSF ***-***-7890 BUDI 100.000,00",
        "4 Feb 2026 Belanja -50.000",
        "05-02-26 Parkir 5000",
    ]
    sent = "\n".join(lines)
    # No holder, address, account number, or balance leaves the app.
    for secret in ("Budi Contoh", "Mawar", "1234567890", "123-456", "Saldo", "14.8", "15.000"):
        assert secret not in sent, secret


def test_a_last_number_that_is_not_a_running_balance_stays() -> None:
    text = "01/02/2026 Kopi 2 x 12.500 25.000\n02/02/2026 Teh 3 x 5.000 15.000\n"
    assert candidate_lines(text) == [
        "01/02/2026 Kopi 2 x 12.500 25.000",
        "02/02/2026 Teh 3 x 5.000 15.000",
    ]


@pytest.mark.parametrize(
    "line",
    [
        "Budi Contoh",
        "Kopi Contoh 25.000",  # no date
        "01/02/2026 Kopi Contoh",  # no amount
        "45/45 Kopi 25.000",  # not a date
        "01/02/2026 Limit Kredit 20.000.000",
        "Jatuh Tempo 15/03/2026 Pembayaran Minimum 500.000",
        "NPWP 01/02/2026 12.345.678",
        "Alamat 01/02/2026 Blok 1234",
        "01/02/2026 Kartu 1234 5678 9012 3456",  # the only number is masked
    ],
)
def test_lines_that_are_never_sent(line: str) -> None:
    assert candidate_lines(line) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Februari 2026\n01/02/2026 x\n31/12/2025 y", 2026),
        ("01/02 Kopi 25.000", None),
        ("Rek 1234202612 dan 2.026", None),
    ],
)
def test_year_hint(text: str, expected: int | None) -> None:
    assert year_hint(text) == expected
