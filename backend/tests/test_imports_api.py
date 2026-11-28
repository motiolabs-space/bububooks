"""Import endpoints: upload, history, preview, and mapping confirmation."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from bububook.api import imports as imports_api
from bububook.core.settings import Settings
from tests.import_fixtures import (
    DEBIT_CREDIT_CSV,
    GOOD_EXTRACTOR_ANSWER,
    PDF_LINES,
    SIMPLE_CSV,
    SIMPLE_XLSX_ROWS,
    UNSIGNED_CSV,
    FakeExtractor,
    write_pdf,
    write_xlsx,
)


def _upload(
    client: TestClient,
    name: str,
    content: bytes | str,
    account_id: int | None = None,
) -> Response:
    body = content.encode("utf-8") if isinstance(content, str) else content
    data = {"account_id": str(account_id)} if account_id is not None else {}
    response: Response = client.post("/api/imports", files={"file": (name, body)}, data=data)
    return response


def _names(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


def test_upload_imports_and_the_same_upload_again_adds_nothing(
    client: TestClient, settings: Settings
) -> None:
    first = _upload(client, "mutasi.csv", SIMPLE_CSV)
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["status"] == "processed"
    assert body["filename"] == "mutasi.csv"
    assert body["source_type"] == "generic_csv"
    assert body["row_count"] == 4
    assert body["duplicate_count"] == 0
    assert body["duplicate"] is False
    assert body["needs_mapping"] is False
    assert body["needs_review"] is False
    assert body["confidence"] >= 0.8
    assert "mapping" not in body
    assert "sha256" not in body

    second = _upload(client, "mutasi.csv", SIMPLE_CSV)
    assert second.status_code == 200
    assert second.json()["duplicate"] is True
    assert second.json()["id"] == body["id"]
    assert second.json()["row_count"] == 4

    history = client.get("/api/imports").json()
    assert len(history) == 1
    assert _names(settings.pending_dir) == []
    assert len(_names(settings.processed_dir)) == 1
    assert _names(settings.inbox_dir) == []


def test_upload_xlsx_with_an_account(client: TestClient, tmp_path: Path) -> None:
    account = client.post("/api/accounts", json={"name": "Akun Contoh", "type": "bank"}).json()
    content = write_xlsx(tmp_path / "mutasi.xlsx", SIMPLE_XLSX_ROWS).read_bytes()
    response = _upload(client, "mutasi.xlsx", content, account_id=account["id"])
    assert response.status_code == 201, response.text
    assert response.json()["source_type"] == "generic_xlsx"
    assert response.json()["row_count"] == 3
    assert response.json()["account_id"] == account["id"]
    assert client.get(f"/api/imports/{response.json()['id']}").json()["row_count"] == 3


def test_upload_rejects_bad_requests(client: TestClient, settings: Settings) -> None:
    assert client.post("/api/imports").status_code == 422
    empty = _upload(client, "kosong.csv", b"")
    assert empty.status_code == 422
    assert empty.json()["detail"] == "Berkas ini kosong."
    unknown_account = _upload(client, "mutasi.csv", SIMPLE_CSV, account_id=77)
    assert unknown_account.status_code == 404
    assert unknown_account.json()["detail"] == "Akun tidak ditemukan."
    assert _upload(client, "mutasi.csv", SIMPLE_CSV, account_id=0).status_code == 422
    assert _upload(client, "mutasi.csv", SIMPLE_CSV, account_id=10**12).status_code == 422
    # Nothing is left behind by a refused upload.
    assert _names(settings.pending_dir) == []
    assert client.get("/api/imports").json() == []


def test_upload_size_limit(
    client: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(imports_api, "MAX_UPLOAD_BYTES", 10)
    response = _upload(client, "mutasi.csv", SIMPLE_CSV)
    assert response.status_code == 413
    assert "terlalu besar" in response.json()["detail"]
    assert _names(settings.pending_dir) == []


def test_upload_of_an_unsupported_file_is_recorded_as_failed(
    client: TestClient, settings: Settings
) -> None:
    response = _upload(client, "..\\..\\catatan.json", "{}")
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "failed"
    assert body["filename"] == "catatan.json"
    assert "belum didukung" in body["error"]
    assert len(_names(settings.failed_dir)) == 1


def test_pdf_upload_without_ai_fails_clearly(client: TestClient, tmp_path: Path) -> None:
    content = write_pdf(tmp_path / "laporan.pdf", PDF_LINES).read_bytes()
    response = _upload(client, "laporan.pdf", content)
    assert response.status_code == 201
    assert response.json()["status"] == "failed"
    assert response.json()["source_type"] == "pdf_text"
    assert "AI sedang nonaktif" in response.json()["error"]


def test_pdf_upload_uses_the_extractor_of_the_app(client: TestClient, tmp_path: Path) -> None:
    client.app.state.ai = FakeExtractor(GOOD_EXTRACTOR_ANSWER)  # type: ignore[attr-defined]
    content = write_pdf(tmp_path / "laporan.pdf", PDF_LINES).read_bytes()
    response = _upload(client, "laporan.pdf", content)
    assert response.status_code == 201
    assert response.json()["status"] == "processed"
    assert response.json()["needs_review"] is True
    assert response.json()["row_count"] == 2


def test_mapping_flow(client: TestClient, settings: Settings) -> None:
    uploaded = _upload(client, "ragu.csv", UNSIGNED_CSV)
    assert uploaded.status_code == 201
    body = uploaded.json()
    assert body["status"] == "pending"
    assert body["needs_mapping"] is True
    assert body["row_count"] == 0
    import_id = body["id"]

    preview = client.get(f"/api/imports/{import_id}/preview")
    assert preview.status_code == 200
    assert preview.json()["columns"] == ["Tanggal", "Keterangan", "Jumlah"]
    assert preview.json()["rows"][1] == ["02/02/2026", "Belanja Contoh", "150000"]
    assert preview.json()["confidence"] < 0.8
    proposal = preview.json()["mapping"]
    assert proposal["date_column"] == 0
    assert proposal["amount_column"] == 2

    url = f"/api/imports/{import_id}/mapping"
    # Missing amount column, a column used twice, an unknown field, a column out of range.
    for bad in (
        {"mapping": {"date_column": 0, "description_column": 1}},
        {"mapping": {"date_column": 0, "description_column": 0, "amount_column": 2}},
        {"mapping": proposal, "lainnya": 1},
        {"mapping": {**proposal, "amount_column": 9}},
        {"mapping": proposal, "account_id": 0},
    ):
        assert client.post(url, json=bad).status_code == 422, bad
    assert client.post(url, json={"mapping": proposal, "account_id": 5}).status_code == 404
    assert client.get(f"/api/imports/{import_id}").json()["status"] == "pending"

    confirmed = client.post(url, json={"mapping": {**proposal, "negate_amount": True}})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "processed"
    assert confirmed.json()["row_count"] == 2
    assert confirmed.json()["needs_mapping"] is False
    assert _names(settings.pending_dir) == []

    assert client.post(url, json={"mapping": proposal}).status_code == 409
    assert client.get(f"/api/imports/{import_id}/preview").status_code == 409


def test_unknown_and_out_of_range_ids(client: TestClient) -> None:
    assert client.get("/api/imports/999").status_code == 404
    assert client.get("/api/imports/999").json()["detail"] == "Riwayat impor tidak ditemukan."
    assert client.get("/api/imports/999/preview").status_code == 404
    mapping = {"mapping": {"date_column": 0, "description_column": 1, "amount_column": 2}}
    assert client.post("/api/imports/999/mapping", json=mapping).status_code == 404
    # An id no database row can have is a validation error, never a 500.
    assert client.get("/api/imports/99999999999999999999").status_code == 422
    assert client.get("/api/imports/0").status_code == 422


def test_account_with_only_import_history_can_be_deleted(client: TestClient) -> None:
    account = client.post("/api/accounts", json={"name": "Akun Contoh", "type": "bank"}).json()
    waiting = _upload(client, "ragu.csv", UNSIGNED_CSV, account_id=account["id"]).json()
    assert waiting["account_id"] == account["id"]
    assert client.delete(f"/api/accounts/{account['id']}").status_code == 204
    assert client.get(f"/api/imports/{waiting['id']}").json()["account_id"] is None


def test_account_with_imported_transactions_cannot_be_deleted(client: TestClient) -> None:
    account = client.post("/api/accounts", json={"name": "Akun Contoh", "type": "bank"}).json()
    _upload(client, "mutasi.csv", SIMPLE_CSV, account_id=account["id"])
    assert client.delete(f"/api/accounts/{account['id']}").status_code == 409


def test_skipped_rows_are_part_of_the_answer(client: TestClient) -> None:
    # Review M1: rows that could not be read are counted, not dropped without a trace.
    with_total = _upload(client, "dk.csv", DEBIT_CREDIT_CSV).json()
    assert (with_total["row_count"], with_total["skipped_count"]) == (3, 1)
    clean = _upload(client, "mutasi.csv", SIMPLE_CSV).json()
    assert clean["skipped_count"] == 0
    listed = {item["filename"]: item["skipped_count"] for item in client.get("/api/imports").json()}
    assert listed == {"dk.csv": 1, "mutasi.csv": 0}
    assert "mapping" not in with_total


MIXED_DATES_CSV = (
    "Tanggal,Keterangan,Jumlah\n"
    "13/01/2026,Kopi Contoh,-25000\n"
    "01/14/2026,Parkir Contoh,-5000\n"
    "05/02/2026,Belanja Contoh,-150000\n"
)


def test_rows_left_out_after_a_confirmed_mapping_are_reported_with_the_reason(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    """E2E round 2, C3: a mixed-date file lost 1 of 3 rows without a word."""
    waiting = _upload(client, "campur.csv", MIXED_DATES_CSV).json()
    assert waiting["status"] == "pending"
    preview = client.get(f"/api/imports/{waiting['id']}/preview").json()
    # The screen can say why this file waits.
    assert preview["mixed_date_order"] is True
    with caplog.at_level("INFO", logger="bububook.services.imports"):
        confirmed = client.post(
            f"/api/imports/{waiting['id']}/mapping", json={"mapping": preview["mapping"]}
        ).json()
    assert (confirmed["row_count"], confirmed["skipped_count"]) == (2, 1)
    assert (confirmed["skipped_date_count"], confirmed["skipped_amount_count"]) == (1, 0)
    listed = client.get("/api/imports").json()[0]
    assert (listed["skipped_count"], listed["skipped_date_count"]) == (1, 1)
    # Counts only in the log, and the skipped rows are among them.
    line = f"import {waiting['id']}: processed, 2 new, 0 duplicate, 1 skipped, 0 far ahead"
    assert line in caplog.messages
    assert "campur" not in caplog.text and "Contoh" not in caplog.text


def test_the_direct_path_reports_the_same_reasons(client: TestClient) -> None:
    # The total row of this file has no date; one more row has a date and no amount.
    text = DEBIT_CREDIT_CSV + "14/02/2026;Catatan tanpa nominal;;;\n"
    body = _upload(client, "dk.csv", text).json()
    assert body["status"] == "processed"
    assert (body["skipped_count"], body["skipped_date_count"], body["skipped_amount_count"]) == (
        2,
        1,
        1,
    )


def test_a_file_in_one_date_order_is_not_called_mixed(client: TestClient) -> None:
    waiting = _upload(client, "ragu.csv", UNSIGNED_CSV).json()
    assert waiting["status"] == "pending"
    preview = client.get(f"/api/imports/{waiting['id']}/preview").json()
    assert preview["mixed_date_order"] is False
