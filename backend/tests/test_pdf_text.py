"""PDF text extraction, number masking, and the plugin registry."""

from datetime import date
from pathlib import Path

import pytest

from bububook.parsers.base import ParseError, RawTransaction, StatementParser
from bububook.parsers.pdf_text import (
    LineCheck,
    candidate_lines,
    check_against_lines,
    day_months_on_line,
    extract_pdf_text,
    mask_numbers,
    parse_extracted_json,
    verify_rows,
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


# --- review fixes -------------------------------------------------------------------------

GROUPED_STATEMENT = """12/11/2026 TRF KE 123 456 7890 BUDI SANTOSO 250.000,00
13/11/2026 BAYAR KARTU 3782 822463 10005 1.000.000
15/11 TARIK TUNAI 12345 67890 100.000
16/11/2026 PEMBELIAN 1.234.567.890 75.000
17/11/2026 TRF 123.456.789.0 TOKO 75.000
18/11/2026 QR 0812 3456 7890 20.000
19/11/2026 TRF 1234 - 5678 - 9012 - 3456 30.000 DB
"""


def test_candidate_lines_mask_numbers_written_in_groups() -> None:
    assert candidate_lines(GROUPED_STATEMENT) == [
        "12/11/2026 TRF KE *** *** 7890 BUDI SANTOSO 250.000,00",
        "13/11/2026 BAYAR KARTU **** ****** *0005 1.000.000",
        "15/11 TARIK TUNAI ***** *7890 100.000",
        "16/11/2026 PEMBELIAN *.***.**7.890 75.000",
        "17/11/2026 TRF ***.***.789.0 TOKO 75.000",
        "18/11/2026 QR **** **** 7890 20.000",
        "19/11/2026 TRF **** - **** - **** - 3456 30.000 DB",
    ]


@pytest.mark.parametrize(
    "line",
    [
        "12/11/2026 TRF KE 123 456 7890",  # a number in groups is not an amount
        "12/11/2026 TRF 12345 67890",
        "12/11/2026 TRF 123.456.789.0",
        "12/11/2026 KARTU 3782 822463 10005",
        "12/11/2026 HP 0812 3456 7890",
    ],
)
def test_a_line_whose_only_number_is_an_account_number_is_not_sent(line: str) -> None:
    assert candidate_lines(line) == []


LINES_SENT = ["01/02/2026 Gaji Contoh 5.000.000", "02/02/2026 Kopi Contoh -25.000,50 DB"]


def test_an_answer_with_more_rows_than_lines_is_rejected() -> None:
    rows = [RawTransaction(date(2026, 2, 1), 5_000_000, "Gaji Contoh")] * 3
    with pytest.raises(ParseError) as excinfo:
        check_against_lines(rows, LINES_SENT)
    assert "lebih banyak" in excinfo.value.message


def test_a_row_whose_amount_is_on_no_line_is_dropped() -> None:
    real = RawTransaction(date(2026, 2, 1), 5_000_000, "Gaji Contoh")
    rounded = RawTransaction(date(2026, 2, 2), -25_001, "Kopi Contoh")
    invented = RawTransaction(date(2026, 2, 3), -9_999_999, "Transfer ke orang lain")
    assert check_against_lines([real, invented], LINES_SENT) == [real]
    assert check_against_lines([rounded, real], LINES_SENT) == [rounded, real]
    assert check_against_lines([invented], LINES_SENT) == []
    assert check_against_lines([], LINES_SENT) == []


# --- the date check (Phase 3 M3, remaining part) ---------------------------------------------


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("01/02/2026 Gaji Contoh 5.000.000", {(1, 2), (2, 1)}),
        ("1-2-26 Gaji Contoh 5.000.000", {(1, 2), (2, 1)}),
        ("25.02.2026 Gaji Contoh 5.000.000", {(25, 2)}),
        ("2026-02-25 Gaji Contoh 5.000.000", {(25, 2)}),
        ("25/02 Gaji Contoh 5.000.000", {(25, 2)}),
        ("25 Februari 2026 Gaji Contoh 5.000.000", {(25, 2)}),
        ("25 Agustus 2026 Gaji Contoh 5.000.000", {(25, 8)}),
        ("25-Feb-26 Gaji Contoh 5.000.000", {(25, 2)}),
        ("25 feb Gaji Contoh 5.000.000", {(25, 2)}),
        ("3 Des 2026 Gaji Contoh 5.000.000", {(3, 12)}),
        ("3 December 2026 Gaji Contoh 5.000.000", {(3, 12)}),
        ("Feb 25, 2026 Gaji Contoh 5.000.000", {(25, 2)}),
        ("01/02 03/02 Gaji Contoh 5.000.000", {(1, 2), (2, 1), (3, 2), (2, 3)}),
        ("Gaji Contoh 5.000.000", set()),
        ("45/13 Gaji Contoh 5.000.000", set()),
    ],
)
def test_day_and_month_are_read_from_a_line_in_every_common_form(
    line: str, expected: set[tuple[int, int]]
) -> None:
    assert day_months_on_line(line) == expected


def test_a_row_with_a_real_amount_on_another_day_is_dropped() -> None:
    real = RawTransaction(date(2026, 2, 1), 5_000_000, "Gaji Contoh")
    moved = RawTransaction(date(2026, 3, 17), -25_000, "Kopi Contoh")
    check = verify_rows([real, moved], LINES_SENT)
    assert check.rows == [real]
    assert (check.dropped, check.undated) == (1, 0)


def test_the_date_must_stand_on_the_line_of_the_amount_not_on_another_line() -> None:
    lines = ["05/02/2026 Gaji Contoh 5.000.000", "17/03/2026 Kopi Contoh 25.000"]
    swapped = [
        RawTransaction(date(2026, 3, 17), 5_000_000, "Gaji Contoh"),
        RawTransaction(date(2026, 2, 5), -25_000, "Kopi Contoh"),
    ]
    assert verify_rows(swapped, lines).rows == []
    right = [
        RawTransaction(date(2026, 2, 5), 5_000_000, "Gaji Contoh"),
        RawTransaction(date(2026, 3, 17), -25_000, "Kopi Contoh"),
    ]
    assert verify_rows(right, lines) == LineCheck(rows=right, dropped=0, undated=0)


def test_the_same_amount_on_two_days_is_accepted_for_either_day() -> None:
    lines = ["05/02/2026 Kopi Contoh 25.000", "17/02/2026 Kopi Contoh 25.000"]
    rows = [
        RawTransaction(date(2026, 2, 5), -25_000, "Kopi Contoh"),
        RawTransaction(date(2026, 2, 17), -25_000, "Kopi Contoh"),
    ]
    assert verify_rows(rows, lines).rows == rows
    assert verify_rows([RawTransaction(date(2026, 2, 6), -25_000, "Kopi")], lines).rows == []


@pytest.mark.parametrize(
    "line",
    [
        "25 Februari 2026 Gaji Contoh 5.000.000",
        "25-Feb-26 Gaji Contoh 5.000.000",
        "25.02.2026 Gaji Contoh 5.000.000",
        "2026-02-25 Gaji Contoh 5.000.000",
        "25/02 Gaji Contoh 5.000.000",
        "02/25/2026 Gaji Contoh 5.000.000",  # month first
        "20/02 25/02 Gaji Contoh 5.000.000",  # transaction day and posting day
    ],
)
def test_a_right_row_is_kept_however_the_line_writes_its_date(line: str) -> None:
    row = RawTransaction(date(2026, 2, 25), 5_000_000, "Gaji Contoh")
    assert verify_rows([row], [line]) == LineCheck(rows=[row], dropped=0, undated=0)
    wrong = RawTransaction(date(2026, 2, 24), 5_000_000, "Gaji Contoh")
    assert verify_rows([wrong], [line]).rows == []


def test_the_year_is_not_compared() -> None:
    row = RawTransaction(date(2025, 2, 25), 5_000_000, "Gaji Contoh")
    assert verify_rows([row], ["25/02/2026 Gaji Contoh 5.000.000"]).rows == [row]


def test_a_row_is_kept_and_counted_when_its_line_has_no_date_that_can_be_read() -> None:
    row = RawTransaction(date(2026, 2, 25), 5_000_000, "Gaji Contoh")
    check = verify_rows([row], ["Selasa pekan lalu Gaji Contoh 5.000.000"])
    assert check == LineCheck(rows=[row], dropped=0, undated=1)
    # A made-up amount is still dropped, with or without a date on the lines.
    invented = RawTransaction(date(2026, 2, 25), -9_999_999, "Karangan")
    assert verify_rows([invented], ["Selasa pekan lalu Gaji Contoh 5.000.000"]).dropped == 1
