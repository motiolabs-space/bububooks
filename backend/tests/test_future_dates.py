"""A transaction dated more than a year ahead is refused (E2E finding B5).

By hand it is a 422 with a clear message; in an import such rows are left out and
counted, and the rest of the file is imported.
"""

import datetime as dt
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from bububook.core.settings import Settings
from bububook.models.enums import ImportStatus
from bububook.services import imports as import_service
from bububook.services.transactions import latest_allowed_date
from tests.import_fixtures import write_text
from tests.ledger_fixtures import TODAY, pin_today, record

FUTURE_CSV = """Tanggal,Keterangan,Jumlah
01/02/2026,Gaji Contoh,5000000
02/02/2031,Kopi Salah Tahun,-25000
19/11/2027,Tepat Setahun,-10000
20/11/2027,Lewat Sehari,-10000
"""

ALL_FUTURE_CSV = """Tanggal,Keterangan,Jumlah
01/02/2031,Gaji Salah Tahun,5000000
02/02/2031,Kopi Salah Tahun,-25000
"""


def test_the_limit_is_one_year_after_today() -> None:
    assert latest_allowed_date(dt.date(2026, 11, 19)) == dt.date(2027, 11, 19)
    assert latest_allowed_date(dt.date(2028, 2, 29)) == dt.date(2029, 2, 28)


def test_a_transaction_years_ahead_is_refused_with_a_clear_message(client: TestClient) -> None:
    pin_today(client)
    response = client.post(
        "/api/transactions", json={"type": "pengeluaran", "amount": 25_000, "date": "2031-11-19"}
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "terlalu jauh di depan" in detail
    assert "19-11-2027" in detail
    assert client.get("/api/transactions").json()["total"] == 0
    # A day too far is refused, exactly one year ahead and anything nearer is fine.
    too_far = client.post(
        "/api/transactions", json={"type": "pengeluaran", "amount": 1, "date": "2027-11-20"}
    )
    assert too_far.status_code == 422
    record(client, "pengeluaran", 25_000, "2027-11-19")
    record(client, "pemasukan", 5_000_000, "2026-12-01")
    record(client, "pengeluaran", 25_000, "2019-01-01")


def test_an_edit_cannot_move_a_transaction_years_ahead(client: TestClient) -> None:
    pin_today(client)
    row = record(client, "pengeluaran", 25_000, "2026-11-19")
    moved = client.patch(f"/api/transactions/{row['id']}", json={"date": "2031-11-19"})
    assert moved.status_code == 422
    assert "terlalu jauh di depan" in moved.json()["detail"]
    assert client.get(f"/api/transactions/{row['id']}").json()["date"] == "2026-11-19"
    near = client.patch(f"/api/transactions/{row['id']}", json={"date": "2026-12-24"})
    assert near.status_code == 200, near.text


def test_an_old_row_with_a_far_date_can_still_be_edited(client: TestClient) -> None:
    # Recorded when 2031 was less than a year away; today it is far ahead again.
    pin_today(client, dt.date(2030, 6, 1))
    row = record(client, "pengeluaran", 25_000, "2031-03-01")
    pin_today(client)
    edited = client.patch(
        f"/api/transactions/{row['id']}", json={"description": "Catatan", "date": "2031-03-01"}
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["description"] == "Catatan"


def test_an_import_skips_and_counts_rows_dated_too_far_ahead(client: TestClient) -> None:
    pin_today(client)
    response = client.post("/api/imports", files={"file": ("masa-depan.csv", FUTURE_CSV.encode())})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "processed"
    assert (body["row_count"], body["future_count"], body["skipped_count"]) == (2, 2, 0)
    dates = sorted(item["date"] for item in client.get("/api/transactions").json()["items"])
    assert dates == ["2026-02-01", "2027-11-19"]
    listed = client.get("/api/imports").json()
    assert [item["future_count"] for item in listed] == [2]


def test_an_import_with_only_far_dates_fails_with_a_message(client: TestClient) -> None:
    pin_today(client)
    response = client.post("/api/imports", files={"file": ("semua.csv", ALL_FUTURE_CSV.encode())})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "failed"
    assert "lebih dari setahun ke depan" in body["error"]
    assert client.get("/api/transactions").json()["total"] == 0


def test_the_cli_line_names_the_skipped_future_rows(
    seeded: Session, settings: Settings, tmp_path: Path
) -> None:
    settings.ensure_data_dirs()
    path = write_text(settings.inbox_dir / "masa-depan.csv", FUTURE_CSV)
    outcome = import_service.import_path(seeded, settings, path, today=TODAY)
    assert outcome.import_file.status == ImportStatus.PROCESSED
    assert import_service.future_rows_of(outcome.import_file) == 2
    assert import_service.describe_outcome(outcome) == (
        "masa-depan.csv: 2 transaksi baru, 0 duplikat dilewati. "
        "2 baris bertanggal lebih dari setahun ke depan dilewati."
    )
