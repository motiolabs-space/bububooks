"""Dates and rupiah amounts read from statement cells."""

from datetime import date, datetime

import pytest

from bububook.parsers.values import (
    Cell,
    cell_text,
    detect_decimal_style,
    has_direction_mark,
    parse_amount,
    parse_date,
)


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        ("2026-02-03", date(2026, 2, 3)),
        ("2026/02/03", date(2026, 2, 3)),
        ("2026-02-03 14:05:09", date(2026, 2, 3)),
        ("2026-02-03T14:05:09Z", date(2026, 2, 3)),
        ("03/02/2026", date(2026, 2, 3)),
        ("3-2-2026", date(2026, 2, 3)),
        ("03.02.2026", date(2026, 2, 3)),
        ("03/02/26", date(2026, 2, 3)),
        ("03/02/2026 09:15", date(2026, 2, 3)),
        ("03/02/2026 09.15.30 WIB", date(2026, 2, 3)),
        ("3 Feb 2026", date(2026, 2, 3)),
        ("03 Februari 2026", date(2026, 2, 3)),
        ("17 Agustus 2026", date(2026, 8, 17)),
        ("05-Mei-2026", date(2026, 5, 5)),
        ("1 Des 26", date(2026, 12, 1)),
        ("9 October 2026", date(2026, 10, 9)),
        ("20260203", date(2026, 2, 3)),
        ("  03/02/2026  ", date(2026, 2, 3)),
        (datetime(2026, 2, 3, 10, 30), date(2026, 2, 3)),
        (date(2026, 2, 3), date(2026, 2, 3)),
    ],
)
def test_parse_date_reads_common_forms(cell: Cell, expected: date) -> None:
    assert parse_date(cell) == expected


@pytest.mark.parametrize(
    "cell",
    ["", "   ", "Total", "31/02/2026", "2026-13-01", "3 Foo 2026", "12345", None, 20260203, 1.5],
)
def test_parse_date_rejects_what_is_not_a_date(cell: Cell) -> None:
    assert parse_date(cell) is None


def test_parse_date_month_first_on_request() -> None:
    assert parse_date("03/04/2026") == date(2026, 4, 3)
    assert parse_date("03/04/2026", day_first=False) == date(2026, 3, 4)


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        ("1250000", 1_250_000),
        ("1.250.000", 1_250_000),
        ("1,250,000", 1_250_000),
        ("1.250.000,00", 1_250_000),
        ("1,250,000.00", 1_250_000),
        ("1.250", 1_250),
        ("1,250", 1_250),
        ("1250.50", 1_251),
        ("1250,49", 1_250),
        ("1250.0", 1_250),
        ("Rp1.250.000", 1_250_000),
        ("Rp 1.250.000,00", 1_250_000),
        ("IDR 1,250,000.00", 1_250_000),
        ("-25.000", -25_000),
        ("- 25.000", -25_000),
        ("-Rp25.000", -25_000),
        ("Rp -25.000", -25_000),
        ("25.000-", -25_000),
        ("(25.000)", -25_000),
        ("+25.000", 25_000),
        ("25.000 DB", -25_000),
        ("25.000,00 DB", -25_000),
        ("25,000.00DR", -25_000),
        ("25.000 CR", 25_000),
        ("25.000 K", 25_000),
        ("\u221225.000", -25_000),
        ("25\u00a0000", 25_000),
        (25_000, 25_000),
        (-25_000, -25_000),
        (25000.0, 25_000),
        (1250.5, 1_251),
        ("0", 0),
        # `,-` is the Indonesian "and no cents", not a minus sign.
        ("1.250.000,-", 1_250_000),
        ("Rp 50.000,-", 50_000),
        ("Rp 50.000,--", 50_000),
        ("50.000.-", 50_000),
        ("-50.000,-", -50_000),
        ("(50.000,-)", -50_000),
        ("50.000,- DB", -50_000),
        ("50.000-", -50_000),
        # A minus and a debit mark both mean money out; a minus on a credit is a reversal.
        ("-50.000 DB", -50_000),
        ("-50.000 CR", -50_000),
        (".5", 1),
        (10**13, 10**13),
    ],
)
def test_parse_amount_reads_rupiah(cell: Cell, expected: int) -> None:
    assert parse_amount(cell) == expected


@pytest.mark.parametrize(
    "cell",
    [
        "",
        "  ",
        "Kopi",
        "12abc",
        "03/02/2026",
        "1.2.3,4,5",
        None,
        float("nan"),
        "Rp",
        "-",
        "DB",
        # Thousands marks must sit before groups of three digits.
        "1.2.3",
        "1.250.00",
        "1.250.000.00",
        "1250,000",
        "1,250.000,00",
        # A letter glued to the number is not a credit mark.
        "50k",
        "50d",
        # Too large to be an amount (and for a 64-bit column).
        "9" * 23,
        10**13 + 1,
        -(10**14),
        1e20,
        # Only Latin digits are read.
        "١٢٣",
    ],
)
def test_parse_amount_rejects_what_is_not_a_number(cell: Cell) -> None:
    assert parse_amount(cell) is None


def test_decimal_style_of_a_column_settles_the_short_cells() -> None:
    # "12,500" alone reads as twelve thousand five hundred. In an English-style column
    # that is right; in an Indonesian-style column "12,5" must be a decimal.
    english: list[Cell] = ["1,250,000.00", "12,500"]
    indonesian: list[Cell] = ["1.250.000,00", "12.500"]
    assert detect_decimal_style(english) == "dot"
    assert detect_decimal_style(indonesian) == "comma"
    assert detect_decimal_style(["1250", 5, None]) is None
    assert parse_amount("12,500", style="dot") == 12_500
    assert parse_amount("12.500", style="comma") == 12_500
    assert parse_amount("12.500", style="dot") == 13
    assert parse_amount("12,5", style="comma") == 13
    # A whole amount has no decimals, whatever the style of the column.
    assert parse_amount("50.000,-", style="dot") == 50_000
    assert parse_amount("50,000.-", style="comma") == 50_000


def test_direction_mark() -> None:
    assert has_direction_mark("25.000 DB")
    assert has_direction_mark("25.000CR")
    assert not has_direction_mark("25.000")
    assert not has_direction_mark("DB")
    assert has_direction_mark("25.000 K")
    assert not has_direction_mark("25k")
    assert not has_direction_mark(25000)


def test_cell_text_is_one_clean_line() -> None:
    assert cell_text("  Kopi   Contoh\n Besar ") == "Kopi Contoh Besar"
    assert cell_text(None) == ""
    assert cell_text(25000.0) == "25000"
    assert cell_text(date(2026, 2, 3)) == "2026-02-03"
