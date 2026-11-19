"""Helpers for the allocation, plan, and dashboard tests."""

import datetime as dt
from typing import Any

from fastapi.testclient import TestClient

from bububook.api.deps import get_today

TODAY = dt.date(2026, 11, 19)


def pin_today(client: TestClient, today: dt.date = TODAY) -> None:
    """Make the API believe it is `today`."""
    client.app.dependency_overrides[get_today] = lambda: today  # type: ignore[attr-defined]


def category_id(client: TestClient, name: str) -> int:
    for category in client.get("/api/categories").json():
        if category["name"] == name:
            return int(category["id"])
    raise AssertionError(name)


def record(client: TestClient, kind: str, amount: int, date: str, **extra: Any) -> dict[str, Any]:
    """Record a transaction by hand. `category` may name a seeded category."""
    payload: dict[str, Any] = {"type": kind, "amount": amount, "date": date, **extra}
    if "category" in payload:
        payload["category_id"] = category_id(client, payload.pop("category"))
    response = client.post("/api/transactions", json=payload)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def income(client: TestClient, amount: int, date: str, **extra: Any) -> dict[str, Any]:
    return record(client, "pemasukan", amount, date, **extra)


def expense(
    client: TestClient, amount: int, date: str, category: str = "Makanan & Minuman", **extra: Any
) -> dict[str, Any]:
    return record(client, "pengeluaran", amount, date, category=category, **extra)


def split_of(client: TestClient, transaction_id: int) -> dict[str, int]:
    response = client.get(f"/api/transactions/{transaction_id}/allocation")
    assert response.status_code == 200, response.text
    return {share["fund_key"]: share["amount"] for share in response.json()["allocations"]}


def funds_of(client: TestClient, month: str) -> dict[str, dict[str, Any]]:
    response = client.get("/api/funds/summary", params={"month": month})
    assert response.status_code == 200, response.text
    return {fund["key"]: fund for fund in response.json()["funds"]}


def save_strategy(client: TestClient, **payload: Any) -> dict[str, Any]:
    response = client.post("/api/strategies", json=payload)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def fund(name: str, percent: Any, key: str | None = None, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"name": name, "percent": percent, **extra}
    if key is not None:
        payload["key"] = key
    return payload


THREE_COLORS = [
    fund("Uang Emas", 1000, "emas"),
    fund("Uang Merah", 6000, "merah"),
    fund("Uang Biru", 2000, "biru"),
    fund("Uang Hijau", 1000, "hijau"),
]
