"""Turn statement cells into dates and integer rupiah.

Cells come from CSV (always text) or XLSX (text, numbers, or dates). Both the
Indonesian (`1.250.000,50`) and the English (`1,250,000.50`) number styles are read.
"""

import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Literal

Cell = str | int | float | datetime | date | None
DecimalStyle = Literal["comma", "dot"]

MONTHS = {
    # Bahasa Indonesia
    "januari": 1,
    "februari": 2,
    "maret": 3,
    "mei": 5,
    "juni": 6,
    "juli": 7,
    "agustus": 8,
    "agu": 8,
    "agt": 8,
    "ags": 8,
    "oktober": 10,
    "okt": 10,
    "nopember": 11,
    "nop": 11,
    "desember": 12,
    "des": 12,
    # English, and the names both languages share
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}

_TIME_TAIL = (
    r"(?:[ T]+\d{1,2}[:.]\d{2}(?:[:.]\d{2})?(?:\.\d+)?"
    r"\s*(?:[AaPp][Mm])?(?:\s*(?:Z|[+-]\d{2}:?\d{2}|WIB|WITA|WIT))?)?"
)
_ISO = re.compile(rf"^(\d{{4}})[-/.](\d{{1,2}})[-/.](\d{{1,2}}){_TIME_TAIL}$")
_NUMERIC = re.compile(rf"^(\d{{1,2}})[-/.](\d{{1,2}})[-/.](\d{{4}}|\d{{2}}){_TIME_TAIL}$")
_NAMED = re.compile(
    rf"^(\d{{1,2}})[-/. ]+([A-Za-z]{{3,9}})\.?,?[-/. ]+(\d{{4}}|\d{{2}}){_TIME_TAIL}$"
)
_COMPACT = re.compile(r"^(\d{4})(\d{2})(\d{2})$")


def is_blank(cell: Cell) -> bool:
    return cell is None or (isinstance(cell, str) and not cell.strip())


def cell_text(cell: Cell) -> str:
    """The cell as one line of text, with runs of whitespace collapsed."""
    if cell is None:
        return ""
    if isinstance(cell, datetime | date):
        return cell.isoformat()
    if isinstance(cell, float) and cell.is_integer():
        return str(int(cell))
    return " ".join(str(cell).split())


def _this_year() -> int:
    return date.today().year


def _year(text: str) -> int:
    """A year as written. Two digits mean this century, unless that lies in the future.

    `05-Jan-99` is 1999, not 2099: a two-digit year more than one year ahead of today
    belongs to the century before. One year ahead stays, for a due date after New Year.
    """
    value = int(text)
    if len(text) != 2:
        return value
    year = 2000 + value
    return year - 100 if year > _this_year() + 1 else year


def _make_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def numeric_date_parts(cell: Cell) -> tuple[int, int] | None:
    """The first two numbers of a `12/03/2026` style date, used to tell day from month."""
    if not isinstance(cell, str):
        return None
    match = _NUMERIC.match(cell.strip())
    return (int(match.group(1)), int(match.group(2))) if match else None


def parse_date(cell: Cell, *, day_first: bool = True) -> date | None:
    """Read a date cell. Returns None when the cell is not a date."""
    if isinstance(cell, datetime):
        return cell.date()
    if isinstance(cell, date):
        return cell
    if not isinstance(cell, str):
        return None
    text = " ".join(cell.split())
    if not text:
        return None
    if match := _ISO.match(text):
        return _make_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    if match := _NUMERIC.match(text):
        first, second = int(match.group(1)), int(match.group(2))
        day, month = (first, second) if day_first else (second, first)
        return _make_date(_year(match.group(3)), month, day)
    if match := _NAMED.match(text):
        month_number = MONTHS.get(match.group(2).casefold())
        if month_number is None:
            return None
        return _make_date(_year(match.group(3)), month_number, int(match.group(1)))
    if match := _COMPACT.match(text):
        year = int(match.group(1))
        if 1990 <= year <= 2100:
            return _make_date(year, int(match.group(2)), int(match.group(3)))
    return None


_CURRENCY = re.compile(r"(?i)(?:rp|idr)\.?")
# A direction mark after the number: `50.000 DB`, `50.000,00CR`. A one-letter mark needs a
# space before it (`50.000 K`), so that `50k` is not read as fifty rupiah in.
_DEBIT_MARK = re.compile(r"(?i)^(.*[0-9)\-])(?:\s*(?:db|dr|debit|debet)|\s+d)\.?$")
_CREDIT_MARK = re.compile(r"(?i)^(.*[0-9)\-])(?:\s*(?:cr|kr|credit|kredit)|\s+[kc])\.?$")
_DIGITS_AND_SEPARATORS = re.compile(r"^[0-9.,]+$")
# `Rp 50.000,-`: the Indonesian way to write "and no cents". It is not a minus sign.
_WHOLE_SUFFIX = re.compile(r"[.,]-+$")
_DIGITS = re.compile(r"^[0-9]*$")
_GROUPED_BY_DOT = re.compile(r"^[0-9]{1,3}(?:\.[0-9]{3})+$")
_GROUPED_BY_COMMA = re.compile(r"^[0-9]{1,3}(?:,[0-9]{3})+$")
# Larger than any real amount, and well inside a 64-bit column.
MAX_AMOUNT = 10**13


def _to_rupiah(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _plain_number(text: str, style: DecimalStyle | None, *, whole: bool = False) -> Decimal | None:
    """`text` holds only digits, dots, and commas. Decide which mark is the decimal one.

    `whole` says the number has no decimals, so every mark separates thousands. Marks that
    separate thousands must sit before groups of exactly three digits: `1.2.3` and
    `1.250.00` are not numbers.
    """
    if not any(char.isdigit() for char in text):
        return None
    decimal_mark: str | None
    if whole:
        decimal_mark = None
    elif style is not None:
        decimal_mark = "," if style == "comma" else "."
    elif "." in text and "," in text:
        decimal_mark = "." if text.rfind(".") > text.rfind(",") else ","
    else:
        mark = "." if "." in text else "," if "," in text else None
        if mark is None:
            decimal_mark = None
        else:
            tail = text.rsplit(mark, 1)[1]
            # `1.250` and `1.250.000` are thousands in rupiah; `1250.5` and `1250,50` are not.
            is_thousands = text.count(mark) > 1 or len(tail) == 3
            decimal_mark = None if is_thousands else mark
    if decimal_mark is not None:
        if text.count(decimal_mark) > 1:
            return None
        integer, _, fraction = text.partition(decimal_mark)
    else:
        integer, fraction = text, ""
    if not _DIGITS.match(fraction):
        return None
    if not (
        _DIGITS.match(integer) or _GROUPED_BY_DOT.match(integer) or _GROUPED_BY_COMMA.match(integer)
    ):
        return None
    digits = integer.replace(".", "").replace(",", "")
    try:
        return Decimal(f"{digits or '0'}.{fraction or '0'}")
    except InvalidOperation:
        return None


def detect_decimal_style(cells: list[Cell]) -> DecimalStyle | None:
    """Look for a cell that shows both marks (`1.250.000,00`); it settles the whole column."""
    for cell in cells:
        if not isinstance(cell, str):
            continue
        last_dot, last_comma = cell.rfind("."), cell.rfind(",")
        if last_dot >= 0 and last_comma >= 0:
            return "dot" if last_dot > last_comma else "comma"
    return None


def has_direction_mark(cell: Cell) -> bool:
    """True for `50.000 DB` or `50.000 CR`: the cell itself says which way the money went."""
    if not isinstance(cell, str):
        return False
    text = _CURRENCY.sub("", cell.replace("\u00a0", " ")).strip()
    return bool(_DEBIT_MARK.match(text) or _CREDIT_MARK.match(text))


def _bounded(rupiah: int) -> int | None:
    return rupiah if -MAX_AMOUNT <= rupiah <= MAX_AMOUNT else None


def parse_amount(cell: Cell, *, style: DecimalStyle | None = None) -> int | None:
    """Read a money cell as signed integer rupiah. Returns None when it is not a number.

    Negative forms: `-50.000`, `50.000-`, `(50.000)`, `50.000 DB`. `CR` marks money in, but
    a minus always wins: `-50.000 CR` is a reversal and stays negative. `50.000,-` is a
    whole amount, not a negative one. Amounts beyond `MAX_AMOUNT` are not accepted.
    """
    if isinstance(cell, bool):
        return None
    if isinstance(cell, int):
        return _bounded(cell)
    if isinstance(cell, float):
        if cell != cell or cell in (float("inf"), float("-inf")):
            return None
        return _bounded(_to_rupiah(Decimal(str(cell))))
    if not isinstance(cell, str):
        return None
    text = _CURRENCY.sub("", cell.replace("\u00a0", " ")).strip()
    if not text:
        return None
    negative = False
    if match := _DEBIT_MARK.match(text):
        text, negative = match.group(1).strip(), True
    elif match := _CREDIT_MARK.match(text):
        text = match.group(1).strip()
    if text.startswith("(") and text.endswith(")"):
        text, negative = text[1:-1].strip(), True
    whole = False
    if match := _WHOLE_SUFFIX.search(text):
        text, whole = text[: match.start()].strip(), True
    if text.startswith(("-", "\u2212")):
        text, negative = text[1:].strip(), True
    elif text.endswith("-"):
        text, negative = text[:-1].strip(), True
    elif text.startswith("+"):
        text = text[1:].strip()
    text = text.replace(" ", "")
    if not _DIGITS_AND_SEPARATORS.match(text):
        return None
    number = _plain_number(text, style, whole=whole)
    if number is None:
        return None
    rupiah = _bounded(_to_rupiah(number))
    if rupiah is None:
        return None
    return -rupiah if negative else rupiah
