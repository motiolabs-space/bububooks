"""Generic CSV/XLSX importer: reading, column detection, and parsing. Synthetic files only."""

from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from bububook.parsers.base import ParseError, RawTransaction
from bububook.parsers.generic_csv import (
    CONFIDENT,
    ColumnMapping,
    column_names,
    detect_columns,
    find_header_row,
    header_signature,
    mapping_fits,
    parse_grid,
    preview_rows,
    read_csv_grid,
    read_grid,
    read_xlsx_grid,
)
from tests.import_fixtures import (
    DEBIT_CREDIT_CSV,
    HEADERLESS_CSV,
    SIMPLE_CSV,
    SIMPLE_XLSX_ROWS,
    UNSIGNED_CSV,
    write_text,
    write_xlsx,
)


def test_simple_csv_is_detected_with_confidence(tmp_path: Path) -> None:
    grid = read_csv_grid(write_text(tmp_path / "contoh.csv", SIMPLE_CSV))
    detection = detect_columns(grid)
    assert detection.mapping == ColumnMapping(
        header_row=0, date_column=0, description_column=1, amount_column=2
    )
    assert detection.confidence >= CONFIDENT
    assert detection.signature is not None
    parsed = parse_grid(grid, detection.mapping)
    assert parsed.skipped_rows == 0
    assert parsed.transactions == [
        RawTransaction(date(2026, 2, 1), 5_000_000, "Gaji Contoh"),
        RawTransaction(date(2026, 2, 2), -25_000, "Kopi Contoh"),
        RawTransaction(date(2026, 2, 3), -150_000, "Belanja Contoh"),
        RawTransaction(date(2026, 2, 4), -5_000, "Parkir Contoh"),
    ]


def test_debit_credit_pair_with_preamble_semicolons_and_total_row(tmp_path: Path) -> None:
    grid = read_csv_grid(write_text(tmp_path / "contoh.csv", DEBIT_CREDIT_CSV))
    assert find_header_row(grid) == 2
    detection = detect_columns(grid)
    assert detection.mapping == ColumnMapping(
        header_row=2, date_column=0, description_column=1, debit_column=2, credit_column=3
    )
    assert detection.confidence >= CONFIDENT
    parsed = parse_grid(grid, detection.mapping)
    # The balance column is never the amount, and the total row is not a transaction.
    assert parsed.skipped_rows == 1
    assert [(item.date, item.amount) for item in parsed.transactions] == [
        (date(2026, 2, 1), 5_000_000),
        (date(2026, 2, 2), -25_000),
        (date(2026, 2, 13), -150_501),
    ]


def test_all_positive_amounts_are_not_trusted(tmp_path: Path) -> None:
    detection = detect_columns(read_csv_grid(write_text(tmp_path / "contoh.csv", UNSIGNED_CSV)))
    assert detection.mapping is not None
    assert detection.confidence < CONFIDENT


def test_headerless_file_with_two_number_columns_is_a_guess(tmp_path: Path) -> None:
    grid = read_csv_grid(write_text(tmp_path / "contoh.csv", HEADERLESS_CSV))
    assert find_header_row(grid) is None
    detection = detect_columns(grid)
    assert detection.signature is None
    assert detection.mapping is not None
    assert detection.mapping.header_row is None
    assert detection.confidence < CONFIDENT


def test_direction_column_gives_the_sign(tmp_path: Path) -> None:
    text = (
        "Tanggal,Keterangan,Jumlah,Jenis\n"
        "01/02/2026,Gaji Contoh,5000000,CR\n"
        "02/02/2026,Kopi Contoh,25000,DB\n"
    )
    grid = read_csv_grid(write_text(tmp_path / "contoh.csv", text))
    detection = detect_columns(grid)
    assert detection.mapping is not None
    assert detection.mapping.direction_column == 3
    assert detection.confidence >= CONFIDENT
    assert [item.amount for item in parse_grid(grid, detection.mapping).transactions] == [
        5_000_000,
        -25_000,
    ]


def test_direction_mark_inside_the_amount_cell(tmp_path: Path) -> None:
    text = (
        "Tanggal;Keterangan;Mutasi\n"
        "01/02/2026;Gaji Contoh;5.000.000,00 CR\n"
        "02/02/2026;Kopi Contoh;25.000,00 DB\n"
    )
    grid = read_csv_grid(write_text(tmp_path / "contoh.csv", text))
    detection = detect_columns(grid)
    assert detection.mapping is not None
    assert detection.confidence >= CONFIDENT
    assert [item.amount for item in parse_grid(grid, detection.mapping).transactions] == [
        5_000_000,
        -25_000,
    ]


def test_month_first_dates_are_recognized_only_with_proof(tmp_path: Path) -> None:
    text = "Date,Description,Amount\n02/13/2026,Sample Shop,-10\n02/14/2026,Sample Pay,20\n"
    grid = read_csv_grid(write_text(tmp_path / "contoh.csv", text))
    detection = detect_columns(grid)
    assert detection.mapping is not None
    assert detection.mapping.day_first is False
    assert parse_grid(grid, detection.mapping).transactions[0].date == date(2026, 2, 13)


def test_negate_amount_and_zero_rows(tmp_path: Path) -> None:
    grid = read_csv_grid(
        write_text(
            tmp_path / "contoh.csv",
            "Tanggal,Keterangan,Jumlah\n01/02/2026,Kopi Contoh,25000\n02/02/2026,Nol Contoh,0\n",
        )
    )
    mapping = ColumnMapping(
        header_row=0, date_column=0, description_column=1, amount_column=2, negate_amount=True
    )
    parsed = parse_grid(grid, mapping)
    assert [item.amount for item in parsed.transactions] == [-25_000]
    assert parsed.skipped_rows == 1


def test_no_date_column_means_no_mapping(tmp_path: Path) -> None:
    grid = read_csv_grid(write_text(tmp_path / "contoh.csv", "Nama,Nilai\nSatu,1\nDua,2\n"))
    detection = detect_columns(grid)
    assert detection.mapping is None
    assert detection.confidence == 0.0


def test_empty_file(tmp_path: Path) -> None:
    assert detect_columns(read_csv_grid(write_text(tmp_path / "kosong.csv", ""))).mapping is None


def test_tab_delimiter_and_latin1_bytes(tmp_path: Path) -> None:
    path = tmp_path / "contoh.tsv"
    path.write_bytes(
        "Tanggal\tKeterangan\tJumlah\n01/02/2026\tCaf\xe9 Contoh\t-25000\n".encode("cp1252")
    )
    grid = read_grid(path)
    detection = detect_columns(grid)
    assert detection.mapping is not None
    assert parse_grid(grid, detection.mapping).transactions == [
        RawTransaction(date(2026, 2, 1), -25_000, "Caf\xe9 Contoh")
    ]


def test_quoted_cells_keep_their_commas(tmp_path: Path) -> None:
    text = 'Tanggal,Keterangan,Jumlah\n01/02/2026,"Kopi, Roti Contoh","-1,250,000.00"\n'
    grid = read_csv_grid(write_text(tmp_path / "contoh.csv", text))
    detection = detect_columns(grid)
    assert detection.mapping is not None
    assert parse_grid(grid, detection.mapping).transactions == [
        RawTransaction(date(2026, 2, 1), -1_250_000, "Kopi, Roti Contoh")
    ]


def test_xlsx_with_real_dates_and_numbers(tmp_path: Path) -> None:
    path = write_xlsx(tmp_path / "contoh.xlsx", SIMPLE_XLSX_ROWS)
    grid = read_xlsx_grid(path)
    detection = detect_columns(grid)
    assert detection.mapping == ColumnMapping(
        header_row=0, date_column=0, description_column=1, amount_column=2
    )
    assert detection.confidence >= CONFIDENT
    assert parse_grid(grid, detection.mapping).transactions == [
        RawTransaction(date(2026, 2, 1), 5_000_000, "Gaji Contoh"),
        RawTransaction(date(2026, 2, 2), -25_000, "Kopi Contoh"),
        RawTransaction(date(2026, 2, 3), -150_000, "Belanja Contoh"),
    ]


def test_xlsx_with_empty_cells_and_text_dates(tmp_path: Path) -> None:
    rows: list[list[object]] = [
        ["Tanggal", "Uraian", "Debit", "Kredit"],
        ["01/02/2026", "Gaji Contoh", None, 5000000],
        ["02/02/2026", "Kopi Contoh", 25000, None],
    ]
    grid = read_grid(write_xlsx(tmp_path / "contoh.xlsx", rows))
    detection = detect_columns(grid)
    assert detection.mapping is not None
    assert [item.amount for item in parse_grid(grid, detection.mapping).transactions] == [
        5_000_000,
        -25_000,
    ]


def test_broken_xlsx_and_unknown_suffix_raise_a_clear_error(tmp_path: Path) -> None:
    broken = tmp_path / "rusak.xlsx"
    broken.write_bytes(b"this is not a workbook")
    with pytest.raises(ParseError) as excinfo:
        read_grid(broken)
    assert "Excel" in excinfo.value.message
    with pytest.raises(ParseError):
        read_grid(write_text(tmp_path / "contoh.json", "{}"))
    binary = tmp_path / "biner.csv"
    binary.write_bytes(b"\x00\x01\x02\x00")
    with pytest.raises(ParseError):
        read_grid(binary)


def test_signature_follows_the_header_not_the_rows(tmp_path: Path) -> None:
    first = read_csv_grid(write_text(tmp_path / "a.csv", SIMPLE_CSV))
    second = read_csv_grid(
        write_text(tmp_path / "b.csv", "tanggal , KETERANGAN,Jumlah\n09/02/2026,Lain Contoh,-1\n")
    )
    other = read_csv_grid(write_text(tmp_path / "c.csv", DEBIT_CREDIT_CSV))
    assert header_signature(first, 0) == header_signature(second, 0)
    assert header_signature(first, 0) != header_signature(other, 2)
    assert header_signature(first, None) is None


def test_mapping_fits_checks_a_remembered_mapping_against_the_file(tmp_path: Path) -> None:
    grid = read_csv_grid(write_text(tmp_path / "contoh.csv", SIMPLE_CSV))
    good = ColumnMapping(header_row=0, date_column=0, description_column=1, amount_column=2)
    wrong_columns = ColumnMapping(
        header_row=0, date_column=1, description_column=0, amount_column=2
    )
    too_wide = ColumnMapping(header_row=0, date_column=0, description_column=1, amount_column=9)
    assert mapping_fits(grid, good)
    assert not mapping_fits(grid, wrong_columns)
    assert not mapping_fits(grid, too_wide)


def test_preview_names_columns_and_shows_a_few_rows(tmp_path: Path) -> None:
    grid = read_csv_grid(write_text(tmp_path / "contoh.csv", HEADERLESS_CSV))
    assert column_names(grid, None) == ["Kolom 1", "Kolom 2", "Kolom 3", "Kolom 4"]
    assert preview_rows(grid, None, limit=1) == [["2026-02-01", "Kopi Contoh", "25000", "975000"]]
    with_header = read_csv_grid(write_text(tmp_path / "b.csv", SIMPLE_CSV))
    assert column_names(with_header, 0) == ["Tanggal", "Keterangan", "Jumlah"]
    assert len(preview_rows(with_header, 0)) == 4


@pytest.mark.parametrize(
    "fields",
    [
        {"date_column": 0, "description_column": 1},
        {"date_column": 0, "description_column": 1, "amount_column": 2, "debit_column": 3},
        {"date_column": 0, "description_column": 0, "amount_column": 2},
        {"date_column": -1, "description_column": 1, "amount_column": 2},
        {"date_column": 0, "description_column": 1, "amount_column": 2, "extra": 1},
    ],
)
def test_mapping_validation(fields: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        ColumnMapping(**fields)  # type: ignore[arg-type]
