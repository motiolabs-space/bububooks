"""The XLSX reader (E2E finding B8: a two-row file took about six seconds).

`read_xlsx_grid` reads with openpyxl in read-only mode instead of pandas. These tests
pin that it still returns exactly the grid the pandas reader returned, and that the
import no longer loads pandas at all.
"""

import datetime as dt
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from openpyxl import Workbook

from bububook.parsers.base import ParseError
from bububook.parsers.generic_csv import (
    Grid,
    detect_columns,
    parse_grid,
    read_xlsx_grid,
    warm_up,
)
from tests.import_fixtures import SIMPLE_XLSX_ROWS, write_xlsx


def _old_plain_cell(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(value, "to_pydatetime"):
        converted = value.to_pydatetime()
        return converted if isinstance(converted, dt.datetime) else None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and value != value:
        return None
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, str | int | float | dt.datetime | dt.date):
        return value
    return str(value)


def _pandas_grid(path: Path) -> Grid:
    """The reader as it was before the change, kept here as the reference."""
    import pandas as pd

    frame = pd.read_excel(path, sheet_name=0, header=None, dtype=object, engine="openpyxl")
    return [[_old_plain_cell(value) for value in row] for row in frame.itertuples(index=False)]


MIXED_ROWS: list[list[object]] = [
    ["Laporan Contoh", None, None, None, None],
    [None, None, None, None, None],
    ["Tanggal", "Keterangan", "Debit", "Kredit", "Saldo"],
    [dt.datetime(2026, 2, 1), "Gaji Contoh", None, 5_000_000, 5_000_000],
    [dt.datetime(2026, 2, 2, 13, 45), "Kopi Contoh", 25_000.0, None, 4_975_000.0],
    [dt.date(2026, 2, 3), "Belanja Contoh", 150_000.5, "", 4_824_999.5],
    ["04/02/2026", "  Parkir Contoh  ", "5.000,00", None, "4.819.999,50"],
    [None, None, None, None, None],
    [dt.time(9, 30), True, False, 0, -1],
    ["NA", "N/A", "null", "None", "nan"],
    ["Total", None, 180_000.5, 5_000_000, None],
    [None, None, None, None, None],
    [None, None, None, None, None],
]


@pytest.mark.parametrize(
    "rows",
    [
        SIMPLE_XLSX_ROWS,
        MIXED_ROWS,
        [["Tanggal", "Jumlah"], [dt.datetime(2026, 2, 1), 1], [None, None, None, None, "x"]],
        [["satu"], [None], ["  "], ["dua"], [3], [None]],
        [[None, None], [None, "isi"]],
    ],
    ids=["simple", "mixed", "ragged", "one-column", "leading-empty"],
)
def test_the_grid_is_the_same_as_the_pandas_reader_gave(
    tmp_path: Path, rows: list[list[object]]
) -> None:
    path = write_xlsx(tmp_path / "contoh.xlsx", rows)
    grid = read_xlsx_grid(path)
    assert grid == _pandas_grid(path)
    # Same values is not enough: 5000000 must stay an int, 12.5 a float.
    assert [[type(cell) for cell in row] for row in grid] == [
        [type(cell) for cell in row] for row in _pandas_grid(path)
    ]


def test_formulas_errors_and_a_second_sheet(tmp_path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(["Tanggal", "Keterangan", "Jumlah"])
    sheet.append([dt.datetime(2026, 2, 1), "Gaji Contoh", 5_000_000])
    sheet.append([dt.datetime(2026, 2, 2), "Rumus", "=C2*2"])
    sheet.append([dt.datetime(2026, 2, 3), "Galat", "#DIV/0!"])
    sheet["C4"].data_type = "e"
    other = workbook.create_sheet("Lain")
    other.append(["bukan", "lembar", "pertama"])
    path = tmp_path / "rumus.xlsx"
    workbook.save(path)
    workbook.close()

    grid = read_xlsx_grid(path)
    assert grid == _pandas_grid(path)
    assert grid[0] == ["Tanggal", "Keterangan", "Jumlah"]
    # A formula saved without a cached value and an error cell are both empty.
    assert grid[2][2] is None
    assert grid[3][2] is None
    assert len(grid) == 4


def test_an_empty_workbook_gives_an_empty_grid(tmp_path: Path) -> None:
    path = write_xlsx(tmp_path / "kosong.xlsx", [])
    assert read_xlsx_grid(path) == []
    assert _pandas_grid(path) == []


def test_the_same_transactions_come_out(tmp_path: Path) -> None:
    path = write_xlsx(tmp_path / "contoh.xlsx", SIMPLE_XLSX_ROWS)
    new, old = read_xlsx_grid(path), _pandas_grid(path)
    mapping = detect_columns(new).mapping
    assert mapping is not None and mapping == detect_columns(old).mapping
    assert parse_grid(new, mapping) == parse_grid(old, mapping)
    assert parse_grid(new, mapping).transactions


def test_the_file_is_closed_after_reading(tmp_path: Path) -> None:
    # Read-only mode keeps the file open until the workbook is closed; an open file
    # cannot be moved to processed/ on Windows.
    path = write_xlsx(tmp_path / "contoh.xlsx", SIMPLE_XLSX_ROWS)
    read_xlsx_grid(path)
    moved = path.rename(tmp_path / "pindah.xlsx")
    assert moved.is_file()
    broken = tmp_path / "rusak.xlsx"
    broken.write_bytes(b"bukan berkas excel")
    with pytest.raises(ParseError):
        read_xlsx_grid(broken)
    broken.unlink()


def test_reading_xlsx_does_not_load_pandas(tmp_path: Path) -> None:
    # The slow part of the first XLSX import was `import pandas` (2 to 6 seconds).
    path = write_xlsx(tmp_path / "contoh.xlsx", SIMPLE_XLSX_ROWS)
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        "from bububook.parsers.generic_csv import read_xlsx_grid, warm_up\n"
        "warm_up()\n"
        "grid = read_xlsx_grid(Path(sys.argv[1]))\n"
        "assert len(grid) > 1, grid\n"
        "assert 'pandas' not in sys.modules\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code, str(path)], capture_output=True, text=True, timeout=120
    )
    assert result.returncode == 0, result.stderr


def test_warm_up_is_safe_to_repeat() -> None:
    warm_up()
    warm_up()
    assert "openpyxl" in sys.modules
