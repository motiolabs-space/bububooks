"""The CSV and XLSX readers refuse a table that is too long or too wide (Phase 2 M6)."""

from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from bububook.core.settings import Settings
from bububook.models import Transaction
from bububook.models.enums import ImportStatus
from bububook.parsers import generic_csv
from bububook.parsers.base import ParseError
from bububook.parsers.generic_csv import (
    MAX_GRID_COLUMNS,
    MAX_GRID_ROWS,
    MSG_TOO_MANY_COLUMNS,
    MSG_TOO_MANY_ROWS,
    read_csv_grid,
    read_xlsx_grid,
)
from bububook.services import imports as service
from tests.import_fixtures import write_text, write_xlsx

HEADER = "Tanggal,Keterangan,Jumlah\n"
ROW = "01/02/2026,Kopi Contoh,-25000\n"


def test_the_limits_leave_room_for_years_of_statements() -> None:
    assert MAX_GRID_ROWS == 200_000
    assert MAX_GRID_COLUMNS == 200
    assert "200.000 baris" in MSG_TOO_MANY_ROWS
    assert "200 kolom" in MSG_TOO_MANY_COLUMNS


def test_a_csv_at_the_row_limit_is_read_and_one_row_more_is_refused(tmp_path: Path) -> None:
    at_limit = write_text(tmp_path / "pas.csv", HEADER + ROW * (MAX_GRID_ROWS - 1))
    assert len(read_csv_grid(at_limit)) == MAX_GRID_ROWS
    above = write_text(tmp_path / "lebih.csv", HEADER + ROW * MAX_GRID_ROWS)
    with pytest.raises(ParseError) as error:
        read_csv_grid(above)
    assert error.value.message == MSG_TOO_MANY_ROWS


def test_a_csv_with_too_many_columns_is_refused(tmp_path: Path) -> None:
    at_limit = write_text(tmp_path / "pas.csv", ",".join(["x"] * MAX_GRID_COLUMNS) + "\n")
    assert len(read_csv_grid(at_limit)[0]) == MAX_GRID_COLUMNS
    above = write_text(tmp_path / "lebar.csv", ",".join(["x"] * (MAX_GRID_COLUMNS + 1)) + "\n")
    with pytest.raises(ParseError) as error:
        read_csv_grid(above)
    assert error.value.message == MSG_TOO_MANY_COLUMNS


def test_an_xlsx_above_the_row_limit_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(generic_csv, "MAX_GRID_ROWS", 50)
    rows: list[list[object]] = [["Tanggal", "Keterangan", "Jumlah"]]
    rows += [["01/02/2026", f"Kopi Contoh {n}", -25000] for n in range(49)]
    assert len(read_xlsx_grid(write_xlsx(tmp_path / "pas.xlsx", rows))) == 50
    rows.append(["01/02/2026", "Satu lagi", -1000])
    with pytest.raises(ParseError) as error:
        read_xlsx_grid(write_xlsx(tmp_path / "lebih.xlsx", rows))
    assert error.value.message == MSG_TOO_MANY_ROWS


def test_an_xlsx_with_too_many_columns_is_refused(tmp_path: Path) -> None:
    at_limit = write_xlsx(tmp_path / "pas.xlsx", [["x"] * MAX_GRID_COLUMNS])
    assert len(read_xlsx_grid(at_limit)[0]) == MAX_GRID_COLUMNS
    above = write_xlsx(tmp_path / "lebar.xlsx", [["x"] * (MAX_GRID_COLUMNS + 1)])
    with pytest.raises(ParseError) as error:
        read_xlsx_grid(above)
    assert error.value.message == MSG_TOO_MANY_COLUMNS


def test_a_cell_far_below_the_data_does_not_fill_the_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # One value in row 5000 would otherwise make a grid of 5000 rows out of two cells.
    monkeypatch.setattr(generic_csv, "MAX_GRID_ROWS", 100)
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet["A1"] = "Tanggal"
    sheet["A5000"] = "jauh"
    path = tmp_path / "jauh.xlsx"
    workbook.save(path)
    workbook.close()
    with pytest.raises(ParseError) as error:
        read_xlsx_grid(path)
    assert error.value.message == MSG_TOO_MANY_ROWS


def test_empty_rows_and_cells_are_counted_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Styled or blank cells carry no data, but walking them still takes time.
    monkeypatch.setattr(generic_csv, "MAX_GRID_CELLS", 500)
    rows: list[list[object]] = [["Tanggal", "Keterangan", "Jumlah"]]
    rows += [["", "", ""] for _ in range(400)]
    with pytest.raises(ParseError) as error:
        read_xlsx_grid(write_xlsx(tmp_path / "kosong.xlsx", rows))
    assert error.value.message == MSG_TOO_MANY_ROWS


def test_empty_rows_at_the_end_are_dropped_and_those_between_are_kept(tmp_path: Path) -> None:
    rows: list[list[object]] = [["a", "b"], [None, None], ["c", None], [None, None], [None]]
    assert read_xlsx_grid(write_xlsx(tmp_path / "sela.xlsx", rows)) == [
        ["a", "b"],
        [None, None],
        ["c", None],
    ]


def test_an_import_of_a_file_that_is_too_long_fails_with_the_message(
    session: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(generic_csv, "MAX_GRID_ROWS", 3)
    settings.ensure_data_dirs()
    path = write_text(settings.inbox_dir / "panjang.csv", HEADER + ROW * 3)
    outcome = service.import_path(session, settings, path)
    assert outcome.import_file.status == ImportStatus.FAILED
    assert outcome.import_file.error == MSG_TOO_MANY_ROWS
    assert [item.name for item in settings.inbox_dir.iterdir()] == []
    assert len(list(settings.failed_dir.iterdir())) == 1
    assert session.scalar(select(func.count()).select_from(Transaction)) == 0
