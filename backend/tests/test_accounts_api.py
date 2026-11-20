"""CRUD for /api/accounts."""

from datetime import date
from typing import Any

from fastapi.testclient import TestClient

from bububook.core.db import make_session_factory
from bububook.models import Transaction
from bububook.models.enums import TransactionType

BCA = {"name": "BCA Tabungan", "type": "bank", "institution": "BCA", "masked_number": "1234567890"}


def _create(client: TestClient, **overrides: Any) -> dict[str, Any]:
    response = client.post("/api/accounts", json={**BCA, **overrides})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def test_list_is_empty_on_a_fresh_database(client: TestClient) -> None:
    response = client.get("/api/accounts")
    assert response.status_code == 200
    assert response.json() == []


def test_create_and_read(client: TestClient) -> None:
    created = _create(client)
    assert created["id"] > 0
    assert created["name"] == "BCA Tabungan"
    assert created["type"] == "bank"
    assert created["institution"] == "BCA"
    assert created["currency"] == "IDR"
    assert created["created_at"] and created["updated_at"]

    assert client.get(f"/api/accounts/{created['id']}").json() == created
    assert client.get("/api/accounts").json() == [created]


def test_account_number_is_masked_before_it_is_stored(client: TestClient) -> None:
    created = _create(client, masked_number="1234-5678-9012-3456")
    assert created["masked_number"] == "****-****-****-3456"
    listed = client.get("/api/accounts").json()[0]
    assert "1234" not in listed["masked_number"]
    # A short number is never kept whole: at least one digit is hidden (P1-L1).
    assert _create(client, masked_number="9876")["masked_number"] == "*876"
    assert _create(client, masked_number="123")["masked_number"] == "*23"
    assert _create(client, masked_number="7")["masked_number"] == "*"
    assert _create(client, masked_number="12345")["masked_number"] == "*2345"
    assert _create(client, masked_number="12-34")["masked_number"] == "*2-34"
    assert _create(client, masked_number="tanpa angka")["masked_number"] == "tanpa angka"


def test_a_number_that_is_already_masked_loses_no_further_digit(client: TestClient) -> None:
    created = _create(client, masked_number="1234567890")
    assert created["masked_number"] == "******7890"
    # A form that sends the stored value back must not eat it away, save after save.
    for _ in range(3):
        again = client.patch(
            f"/api/accounts/{created['id']}", json={"masked_number": created["masked_number"]}
        ).json()
        assert again["masked_number"] == "******7890"
    short = _create(client, masked_number="9876")
    again = client.patch(
        f"/api/accounts/{short['id']}", json={"masked_number": short["masked_number"]}
    ).json()
    assert again["masked_number"] == "*876"


def test_name_and_institution_are_stored_as_typed(client: TestClient) -> None:
    """Only the number field is masked: free text is the user's own (P1-L8)."""
    created = _create(client, name="  Tabungan 1234567890  ", institution="Bank Contoh 0987654321")
    assert created["name"] == "Tabungan 1234567890"
    assert created["institution"] == "Bank Contoh 0987654321"
    listed = client.get(f"/api/accounts/{created['id']}").json()
    assert (listed["name"], listed["institution"]) == (created["name"], created["institution"])


def test_optional_fields_default_to_null(client: TestClient) -> None:
    response = client.post("/api/accounts", json={"name": "  Dompet  ", "type": "cash"})
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Dompet"
    assert body["institution"] is None
    assert body["masked_number"] is None
    blank = _create(client, institution="  ", masked_number="")
    assert blank["institution"] is None
    assert blank["masked_number"] is None


def test_every_account_type_is_accepted(client: TestClient) -> None:
    for account_type in ("bank", "credit_card", "ewallet", "marketplace", "cash"):
        assert _create(client, type=account_type)["type"] == account_type


def test_invalid_input_is_rejected(client: TestClient) -> None:
    bad_bodies: list[dict[str, Any]] = [
        {"type": "bank"},
        {"name": "", "type": "bank"},
        {"name": "   ", "type": "bank"},
        {"name": "x" * 121, "type": "bank"},
        {"name": "Tabungan", "type": "crypto"},
        {"name": "Tabungan", "type": "bank", "currency": "USD"},
        {"name": "Tabungan", "type": "bank", "unknown": 1},
    ]
    for body in bad_bodies:
        assert client.post("/api/accounts", json=body).status_code == 422, body
    assert client.get("/api/accounts").json() == []


def test_update_changes_only_the_given_fields(client: TestClient) -> None:
    created = _create(client)
    response = client.patch(f"/api/accounts/{created['id']}", json={"name": "BCA Utama"})
    assert response.status_code == 200
    updated = response.json()
    assert updated["name"] == "BCA Utama"
    assert updated["type"] == "bank"
    assert updated["institution"] == "BCA"
    assert updated["masked_number"] == created["masked_number"]

    cleared = client.patch(f"/api/accounts/{created['id']}", json={"institution": None}).json()
    assert cleared["institution"] is None
    assert cleared["name"] == "BCA Utama"

    remasked = client.patch(
        f"/api/accounts/{created['id']}", json={"masked_number": "5555666677778888"}
    ).json()
    assert remasked["masked_number"] == "************8888"


def test_update_rejects_bad_values(client: TestClient) -> None:
    created = _create(client)
    url = f"/api/accounts/{created['id']}"
    assert client.patch(url, json={"name": None}).status_code == 422
    assert client.patch(url, json={"type": None}).status_code == 422
    assert client.patch(url, json={"type": "crypto"}).status_code == 422
    assert client.patch(url, json={"currency": "USD"}).status_code == 422
    assert client.get(url).json()["name"] == "BCA Tabungan"


def test_delete(client: TestClient) -> None:
    created = _create(client)
    response = client.delete(f"/api/accounts/{created['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/api/accounts").json() == []
    assert client.get(f"/api/accounts/{created['id']}").status_code == 404


def test_missing_account_is_a_404_in_bahasa_indonesia(client: TestClient) -> None:
    for response in (
        client.get("/api/accounts/999"),
        client.patch("/api/accounts/999", json={"name": "x"}),
        client.delete("/api/accounts/999"),
    ):
        assert response.status_code == 404
        assert response.json() == {"detail": "Akun tidak ditemukan."}


def test_account_with_transactions_cannot_be_deleted(client: TestClient) -> None:
    created = _create(client)
    factory = make_session_factory(client.app.state.engine)  # type: ignore[attr-defined]
    with factory() as session:
        session.add(
            Transaction(
                account_id=created["id"],
                date=date(2026, 11, 1),
                type=TransactionType.PENGELUARAN,
                amount=-10_000,
                description="Parkir",
                dedup_hash="a" * 64,
            )
        )
        session.commit()

    response = client.delete(f"/api/accounts/{created['id']}")
    assert response.status_code == 409
    assert "transaksi" in response.json()["detail"]
    assert len(client.get("/api/accounts").json()) == 1
