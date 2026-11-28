"""CRUD for /api/categories."""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from bububook.core.db import make_session_factory
from bububook.models import Rule, Transaction
from bububook.models.enums import TransactionType
from bububook.services.names import name_key


def _create(client: TestClient, **body: Any) -> dict[str, Any]:
    response = client.post("/api/categories", json=body)
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def _by_name(client: TestClient, name: str) -> dict[str, Any]:
    matches = [item for item in client.get("/api/categories").json() if item["name"] == name]
    assert len(matches) == 1, name
    found: dict[str, Any] = matches[0]
    return found


def test_list_returns_the_seeded_categories(client: TestClient) -> None:
    response = client.get("/api/categories")
    assert response.status_code == 200
    items = response.json()
    assert {"expense", "income", "transfer"} == {item["kind"] for item in items}
    lainnya = _by_name(client, "Lainnya")
    assert lainnya["kind"] == "expense"
    assert lainnya["parent_id"] is None
    assert lainnya["fund_key"] == "merah"
    assert _by_name(client, "Zakat")["fund_key"] == "emas"


def test_list_can_filter_by_kind(client: TestClient) -> None:
    income = client.get("/api/categories", params={"kind": "income"}).json()
    assert income
    assert {item["kind"] for item in income} == {"income"}
    assert all(item["fund_key"] is None for item in income)
    assert client.get("/api/categories", params={"kind": "nope"}).status_code == 422


def test_create_top_level_expense_category(client: TestClient) -> None:
    created = _create(
        client, name="  Hewan Peliharaan ", kind="expense", fund_key="merah", icon="🐈"
    )
    assert created["name"] == "Hewan Peliharaan"
    assert created["parent_id"] is None
    assert created["fund_key"] == "merah"
    assert created["icon"] == "🐈"
    assert client.get(f"/api/categories/{created['id']}").json() == created


def test_subcategory_inherits_from_its_parent(client: TestClient) -> None:
    parent = _by_name(client, "Zakat, Infaq, Sedekah")
    child = _create(client, name="Wakaf", kind="expense", parent_id=parent["id"])
    assert child["parent_id"] == parent["id"]
    assert child["fund_key"] == "emas"
    assert child["icon"] == parent["icon"]
    assert child["color"] == parent["color"]


def test_subcategory_may_use_another_fund(client: TestClient) -> None:
    parent = _by_name(client, "Kesehatan")
    child = _create(
        client, name="Medical Check Up", kind="expense", parent_id=parent["id"], fund_key="hijau"
    )
    assert child["fund_key"] == "hijau"


def test_income_and_transfer_categories_have_no_fund(client: TestClient) -> None:
    assert _create(client, name="Dividen", kind="income")["fund_key"] is None
    assert _create(client, name="Pindah Buku", kind="transfer")["fund_key"] is None
    response = client.post(
        "/api/categories", json={"name": "Royalti", "kind": "income", "fund_key": "merah"}
    )
    assert response.status_code == 422


def test_expense_category_needs_a_fund_of_the_active_strategy(client: TestClient) -> None:
    missing = client.post("/api/categories", json={"name": "Hobi", "kind": "expense"})
    assert missing.status_code == 422
    assert "Pos Dana" in missing.json()["detail"]
    unknown = client.post(
        "/api/categories", json={"name": "Hobi", "kind": "expense", "fund_key": "ungu"}
    )
    assert unknown.status_code == 422
    assert "Pos Dana" in unknown.json()["detail"]


def test_only_two_levels_are_allowed(client: TestClient) -> None:
    child = _by_name(client, "Zakat")
    response = client.post(
        "/api/categories",
        json={"name": "Zakat Fitrah", "kind": "expense", "parent_id": child["id"]},
    )
    assert response.status_code == 422
    assert "dua tingkat" in response.json()["detail"]


def test_parent_must_exist_and_share_the_kind(client: TestClient) -> None:
    missing = client.post(
        "/api/categories", json={"name": "Hobi", "kind": "expense", "parent_id": 99_999}
    )
    assert missing.status_code == 422
    income_parent = _by_name(client, "Gaji")
    mixed = client.post(
        "/api/categories",
        json={
            "name": "Hobi",
            "kind": "expense",
            "fund_key": "merah",
            "parent_id": income_parent["id"],
        },
    )
    assert mixed.status_code == 422


def test_sibling_names_must_be_unique(client: TestClient) -> None:
    duplicate = client.post("/api/categories", json={"name": "gaji", "kind": "income"})
    assert duplicate.status_code == 409
    # The same name under another parent is fine.
    parent = _by_name(client, "Pendidikan")
    assert _create(client, name="Gaji", kind="expense", parent_id=parent["id"])["id"] > 0


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Ébène", "ÉBÈNE"),
        ("École", "école"),
        ("Straße", "STRASSE"),
        ("Ébène", "Ébène"),  # the same letters written with combining accents
        ("Kopi  Susu", "kopi susu"),
    ],
)
def test_sibling_names_are_compared_without_case_for_any_alphabet(
    client: TestClient, first: str, second: str
) -> None:
    # Folded in Python, so SQLite and PostgreSQL give the same answer.
    created = _create(client, name=first, kind="income")
    duplicate = client.post("/api/categories", json={"name": second, "kind": "income"})
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": "Nama kategori ini sudah dipakai."}
    other = _create(client, name="Lain sendiri", kind="income")
    renamed = client.patch(f"/api/categories/{other['id']}", json={"name": second})
    assert renamed.status_code == 409
    # A category may change the case of its own name.
    own = client.patch(f"/api/categories/{created['id']}", json={"name": second})
    assert own.status_code == 200
    # Another kind is another list.
    assert _create(client, name=second, kind="expense", fund_key="merah")["id"] > 0


def test_name_key_is_the_same_for_every_spelling_of_a_name() -> None:
    assert name_key("Ébène") == name_key("ÉBÈNE") == name_key("Ébène")
    assert name_key(" Dana   Darurat ") == name_key("dana darurat")
    assert name_key("Ébène") != name_key("Ebene")


def test_invalid_input_is_rejected(client: TestClient) -> None:
    bad_bodies: list[dict[str, Any]] = [
        {"kind": "income"},
        {"name": "", "kind": "income"},
        {"name": "x" * 81, "kind": "income"},
        {"name": "Hadiah", "kind": "gift"},
        {"name": "Hadiah", "kind": "income", "color": "merah"},
        {"name": "Hadiah", "kind": "income", "unknown": True},
    ]
    for body in bad_bodies:
        assert client.post("/api/categories", json=body).status_code == 422, body


def test_update_name_fund_icon_and_color(client: TestClient) -> None:
    created = _create(client, name="Hobi", kind="expense", fund_key="merah")
    url = f"/api/categories/{created['id']}"
    response = client.patch(
        url, json={"name": "Hobi & Koleksi", "fund_key": "biru", "icon": "🎨", "color": "#79afc4"}
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["name"] == "Hobi & Koleksi"
    assert updated["fund_key"] == "biru"
    assert updated["icon"] == "🎨"
    assert updated["color"] == "#79afc4"
    assert updated["kind"] == "expense"

    only_icon = client.patch(url, json={"icon": None}).json()
    assert only_icon["icon"] is None
    assert only_icon["name"] == "Hobi & Koleksi"
    assert only_icon["fund_key"] == "biru"


def test_update_rejects_bad_values(client: TestClient) -> None:
    created = _create(client, name="Hobi", kind="expense", fund_key="merah")
    url = f"/api/categories/{created['id']}"
    assert client.patch(url, json={"name": None}).status_code == 422
    assert client.patch(url, json={"kind": "income"}).status_code == 422
    assert client.patch(url, json={"fund_key": "ungu"}).status_code == 422
    assert client.patch(url, json={"fund_key": None}).status_code == 422
    assert client.patch(url, json={"name": "Lainnya"}).status_code == 409
    assert client.patch(url, json={"parent_id": created["id"]}).status_code == 422
    assert client.get(url).json() == created


def test_update_can_move_a_category_between_levels(client: TestClient) -> None:
    created = _create(client, name="Hobi", kind="expense", fund_key="merah")
    url = f"/api/categories/{created['id']}"
    parent = _by_name(client, "Hiburan")
    moved = client.patch(url, json={"parent_id": parent["id"]}).json()
    assert moved["parent_id"] == parent["id"]
    assert moved["fund_key"] == "merah"
    back = client.patch(url, json={"parent_id": None}).json()
    assert back["parent_id"] is None

    # A category that has subcategories cannot become a subcategory itself.
    response = client.patch(f"/api/categories/{parent['id']}", json={"parent_id": created["id"]})
    assert response.status_code == 422
    # Nor can anything move under a subcategory.
    child = _by_name(client, "Langganan")
    assert client.patch(url, json={"parent_id": child["id"]}).status_code == 422


def test_delete_leaf_category(client: TestClient) -> None:
    created = _create(client, name="Hobi", kind="expense", fund_key="merah")
    response = client.delete(f"/api/categories/{created['id']}")
    assert response.status_code == 204
    assert client.get(f"/api/categories/{created['id']}").status_code == 404


def test_category_with_subcategories_cannot_be_deleted(client: TestClient) -> None:
    parent = _by_name(client, "Tagihan")
    response = client.delete(f"/api/categories/{parent['id']}")
    assert response.status_code == 409
    assert "subkategori" in response.json()["detail"]


def test_category_in_use_cannot_be_deleted(client: TestClient) -> None:
    by_transaction = _create(client, name="Hobi", kind="expense", fund_key="merah")
    by_rule = _create(client, name="Koleksi", kind="expense", fund_key="merah")
    factory = make_session_factory(client.app.state.engine)  # type: ignore[attr-defined]
    with factory() as session:
        session.add(
            Transaction(
                category_id=by_transaction["id"],
                date=date(2026, 11, 1),
                type=TransactionType.PENGELUARAN,
                amount=-50_000,
                description="Cat air",
                dedup_hash="a" * 64,
            )
        )
        session.add(Rule(pattern="kartu pos", category_id=by_rule["id"]))
        session.commit()

    first = client.delete(f"/api/categories/{by_transaction['id']}")
    assert first.status_code == 409
    assert "transaksi" in first.json()["detail"]
    second = client.delete(f"/api/categories/{by_rule['id']}")
    assert second.status_code == 409
    assert "aturan" in second.json()["detail"]


@pytest.mark.parametrize("name", ["Lainnya", "Pemasukan Lainnya"])
def test_the_fallback_categories_cannot_be_deleted(client: TestClient, name: str) -> None:
    # P1-L7: rows that match nothing are parked there.
    fallback = _by_name(client, name)
    response = client.delete(f"/api/categories/{fallback['id']}")
    assert response.status_code == 409
    assert name in response.json()["detail"]
    assert "tidak bisa dihapus" in response.json()["detail"]
    assert client.get(f"/api/categories/{fallback['id']}").status_code == 200


def test_another_category_with_the_fallback_name_can_be_deleted(client: TestClient) -> None:
    parent = _by_name(client, "Belanja")
    child = _create(client, name="lainnya", kind="expense", parent_id=parent["id"])
    transfer = _create(client, name="Lainnya", kind="transfer")
    assert client.delete(f"/api/categories/{child['id']}").status_code == 204
    assert client.delete(f"/api/categories/{transfer['id']}").status_code == 204
    # The fallback itself is still there and still refused.
    assert client.delete(f"/api/categories/{_by_name(client, 'Lainnya')['id']}").status_code == 409


@pytest.mark.parametrize(
    ("name", "amount", "kind"),
    [("Lainnya", -25_000, "pengeluaran"), ("Pemasukan Lainnya", 25_000, "pemasukan")],
)
def test_a_renamed_fallback_is_still_the_fallback(
    client: TestClient, name: str, amount: int, kind: str
) -> None:
    """E2E round 2, C1: rename then delete removed the fallback."""
    fallback = _by_name(client, name)
    url = f"/api/categories/{fallback['id']}"
    assert client.patch(url, json={"name": "Serba-serbi"}).status_code == 200
    refused = client.delete(url)
    assert refused.status_code == 409
    assert "Serba-serbi tidak bisa dihapus" in refused.json()["detail"]
    # A row that matches nothing still lands in it, under its new name.
    with make_session_factory(client.app.state.engine)() as session:  # type: ignore[attr-defined]
        session.add(
            Transaction(
                date=date(2026, 3, 1),
                type=TransactionType(kind),
                amount=amount,
                description="ZZZ TIDAK DIKENAL",
                dedup_hash=f"c1-{kind}",
            )
        )
        session.commit()
    assert client.post("/api/categorize", json={}).status_code == 200
    rows = client.get("/api/transactions").json()["items"]
    assert [row["category_id"] for row in rows] == [fallback["id"]]


def test_a_new_category_with_the_old_fallback_name_is_ordinary(client: TestClient) -> None:
    fallback = _by_name(client, "Lainnya")
    assert (
        client.patch(f"/api/categories/{fallback['id']}", json={"name": "Serba-serbi"}).status_code
        == 200
    )
    other = _create(client, name="Lainnya", kind="expense", fund_key="merah")
    assert client.delete(f"/api/categories/{other['id']}").status_code == 204
    assert client.delete(f"/api/categories/{fallback['id']}").status_code == 409


def test_the_fallback_cannot_become_a_subcategory(client: TestClient) -> None:
    fallback = _by_name(client, "Lainnya")
    parent = _by_name(client, "Belanja")
    response = client.patch(f"/api/categories/{fallback['id']}", json={"parent_id": parent["id"]})
    assert response.status_code == 409
    assert "subkategori" in response.json()["detail"]


def test_get_session_rolls_back_what_a_failed_request_left_behind(client: TestClient) -> None:
    """`core.db.get_session`: "one session per request, rolled back on error" (P1-L8)."""
    from collections.abc import Generator
    from types import SimpleNamespace
    from typing import cast

    from sqlalchemy.orm import Session

    from bububook.core.db import get_session
    from bububook.models import Account
    from bububook.models.enums import AccountType

    app = client.app
    request = SimpleNamespace(app=app)
    dependency = cast("Generator[Session, None, None]", get_session(request))  # type: ignore[arg-type]
    session = next(dependency)
    session.add(Account(name="Setengah jalan", type=AccountType.CASH))
    session.flush()
    with pytest.raises(RuntimeError, match="gagal"):
        dependency.throw(RuntimeError("gagal"))
    assert client.get("/api/accounts").json() == []

    # A refused change leaves the row as it was, through the API as well.
    category = _by_name(client, "Tagihan")
    refused = client.patch(f"/api/categories/{category['id']}", json={"name": "Belanja"})
    assert refused.status_code == 409
    assert client.get(f"/api/categories/{category['id']}").json()["name"] == "Tagihan"


def test_missing_category_is_a_404_in_bahasa_indonesia(client: TestClient) -> None:
    for response in (
        client.get("/api/categories/99999"),
        client.patch("/api/categories/99999", json={"name": "x"}),
        client.delete("/api/categories/99999"),
    ):
        assert response.status_code == 404
        assert response.json() == {"detail": "Kategori tidak ditemukan."}
