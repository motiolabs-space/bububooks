"""A strategy change for a coming month is scheduled (PRD F2 customization 4).

Until its month comes the current version stays in force for everything; then the
change becomes a real version that starts in the month it was scheduled for.
"""

import datetime as dt
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from bububook.models import AllocationStrategy, Category
from bububook.schemas.strategies import StrategyCreate
from bububook.services.strategy_changes import (
    apply_due,
    cancel_scheduled,
    save_strategy,
    scheduled_strategy,
)
from tests.ledger_fixtures import (
    TODAY,
    expense,
    fund,
    funds_of,
    income,
    pin_today,
    split_of,
)

OLD_SPLIT = {"emas": 1_000_000, "merah": 6_000_000, "biru": 2_000_000, "hijau": 1_000_000}
NEW_FUNDS = [
    fund("Uang Emas", 1000, "emas"),
    fund("Uang Merah", 5000, "merah"),
    fund("Uang Biru", 3000, "biru"),
    fund("Uang Hijau", 1000, "hijau"),
]
NEW_SPLIT = {"emas": 1_000_000, "merah": 5_000_000, "biru": 3_000_000, "hijau": 1_000_000}
DECEMBER = dt.date(2026, 12, 1)


@pytest.fixture(autouse=True)
def _today(client: TestClient) -> None:
    pin_today(client)  # 19 November 2026


def _schedule(client: TestClient, **payload: Any) -> dict[str, Any]:
    payload.setdefault("effective_from", "2026-12-01")
    response = client.post("/api/strategies", json=payload)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def _active(client: TestClient) -> dict[str, Any]:
    body: dict[str, Any] = client.get("/api/strategies/active").json()
    return body


def test_a_change_for_next_month_is_scheduled_and_nothing_else_changes(
    client: TestClient,
) -> None:
    before = _active(client)
    answer = _schedule(client, funds=NEW_FUNDS)

    # The answer is the strategy that stays in force, with the change that waits.
    assert answer["id"] == before["id"]
    assert [item["percent"] for item in answer["funds"]] == [1000, 6000, 2000, 1000]
    scheduled = answer["scheduled"]
    assert scheduled["effective_from"] == "2026-12-01"
    assert scheduled["is_modified"] is True
    assert [(item["key"], item["percent"]) for item in scheduled["funds"]] == [
        ("emas", 1000),
        ("merah", 5000),
        ("biru", 3000),
        ("hijau", 1000),
    ]
    assert _active(client)["scheduled"] == scheduled
    # No version was added, and this month still splits the old way.
    assert len(client.get("/api/strategies").json()) == 1
    row = income(client, 10_000_000, "2026-11-19")
    assert split_of(client, row["id"]) == OLD_SPLIT
    summary = client.get("/api/funds/summary").json()
    assert summary["strategy"]["id"] == before["id"]
    assert [item["planned_percent"] for item in summary["funds"]] == [1000, 6000, 2000, 1000]


def test_incomes_before_and_after_the_switch_month_use_the_right_split(
    client: TestClient,
) -> None:
    october = income(client, 10_000_000, "2026-10-25")
    november = income(client, 10_000_000, "2026-11-10")
    expense(client, 1_500_000, "2026-11-11")
    _schedule(client, funds=NEW_FUNDS)
    late_november = income(client, 10_000_000, "2026-11-19")
    months_before = {month: funds_of(client, month) for month in ("2026-10", "2026-11")}
    dashboard_before = client.get("/api/dashboard").json()["funds"]
    ledger_before = client.get("/api/allocations", params={"month": "2026-11"}).json()

    # The month comes: the first request turns the change into the active version.
    pin_today(client, dt.date(2026, 12, 3))
    active = _active(client)
    assert active["scheduled"] is None
    assert active["effective_from"] == "2026-12-01"
    assert active["is_modified"] is True
    assert [item["percent"] for item in active["funds"]] == [1000, 5000, 3000, 1000]
    assert len(client.get("/api/strategies").json()) == 2

    december = income(client, 10_000_000, "2026-12-03")
    assert split_of(client, december["id"]) == NEW_SPLIT
    for row in (october, november, late_november):
        assert split_of(client, row["id"]) == OLD_SPLIT
    # The months before the switch read exactly as they did.
    assert {month: funds_of(client, month) for month in ("2026-10", "2026-11")} == months_before
    assert client.get("/api/allocations", params={"month": "2026-11"}).json() == ledger_before
    november_dashboard = client.get("/api/dashboard", params={"month": "2026-11"}).json()
    assert november_dashboard["funds"] == dashboard_before
    december_summary = client.get("/api/funds/summary", params={"month": "2026-12"}).json()
    assert december_summary["strategy"]["id"] == active["id"]


def test_an_income_dated_in_the_switch_month_follows_the_new_version_once_it_starts(
    client: TestClient,
) -> None:
    _schedule(client, funds=NEW_FUNDS)
    # Recorded ahead of time (a salary dated 1 December, typed in on 19 November).
    early = income(client, 10_000_000, "2026-12-01")
    assert split_of(client, early["id"]) == OLD_SPLIT
    pin_today(client, DECEMBER)
    assert split_of(client, early["id"]) == NEW_SPLIT


def test_the_version_starts_in_its_month_even_when_the_app_is_opened_later(
    client: TestClient,
) -> None:
    _schedule(client, funds=NEW_FUNDS)
    december = income(client, 10_000_000, "2026-12-15")
    pin_today(client, dt.date(2027, 2, 9))
    assert _active(client)["effective_from"] == "2026-12-01"
    assert split_of(client, december["id"]) == NEW_SPLIT
    row = income(client, 10_000_000, "2027-02-09")
    assert split_of(client, row["id"]) == NEW_SPLIT


def test_cancel_removes_the_scheduled_change(client: TestClient) -> None:
    _schedule(client, template_key="sederhana")
    assert _active(client)["scheduled"]["name"] == "Sederhana"
    assert client.delete("/api/strategies/scheduled").status_code == 204
    assert _active(client)["scheduled"] is None
    # Cancelling again is harmless.
    assert client.delete("/api/strategies/scheduled").status_code == 204

    pin_today(client, dt.date(2026, 12, 3))
    active = _active(client)
    assert active["template_key"] == "tiga_warna_uang"
    assert active["effective_from"] == "2000-01-01"
    row = income(client, 10_000_000, "2026-12-03")
    assert split_of(client, row["id"]) == OLD_SPLIT
    assert len(client.get("/api/strategies").json()) == 1


def test_a_new_save_replaces_the_scheduled_change(client: TestClient) -> None:
    _schedule(client, template_key="sederhana")
    # Another change for a later month: only this one waits now.
    second = _schedule(client, funds=NEW_FUNDS, effective_from="2027-01-01")
    assert second["scheduled"]["effective_from"] == "2027-01-01"
    assert [item["percent"] for item in second["scheduled"]["funds"]] == [1000, 5000, 3000, 1000]

    # A change that starts this month takes effect now and clears what was waiting.
    now = client.post("/api/strategies", json={"template_key": "lunasi_utang"})
    assert now.status_code == 201, now.text
    assert now.json()["scheduled"] is None
    assert now.json()["template_key"] == "lunasi_utang"
    pin_today(client, dt.date(2027, 1, 5))
    assert _active(client)["template_key"] == "lunasi_utang"
    assert len(client.get("/api/strategies").json()) == 2


def test_a_reset_can_be_scheduled_and_a_reset_now_clears_the_schedule(
    client: TestClient,
) -> None:
    saved = client.post("/api/strategies", json={"funds": NEW_FUNDS})
    assert saved.status_code == 201
    later = client.post("/api/strategies/reset", json={"effective_from": "2026-12-01"})
    assert later.status_code == 201, later.text
    assert later.json()["is_modified"] is True
    assert later.json()["scheduled"]["is_modified"] is False
    assert [item["percent"] for item in later.json()["scheduled"]["funds"]] == [
        1000,
        6000,
        2000,
        1000,
    ]
    now = client.post("/api/strategies/reset")
    assert now.status_code == 201
    assert now.json()["is_modified"] is False
    assert now.json()["scheduled"] is None


def test_a_scheduled_change_of_funds_moves_categories_only_when_it_starts(
    client: TestClient,
) -> None:
    def keys() -> set[str]:
        return {
            item["fund_key"]
            for item in client.get("/api/categories").json()
            if item["kind"] == "expense"
        }

    before = keys()
    _schedule(client, template_key="sederhana")
    assert keys() == before
    spent = expense(client, 100_000, "2026-11-19")
    assert funds_of(client, "2026-11")["merah"]["used"] == 100_000

    pin_today(client, DECEMBER)
    assert keys() <= {"harian", "simpanan", "lain"}
    # The November expense stays in the fund it was recorded with.
    assert funds_of(client, "2026-11")["merah"]["used"] == 100_000
    assert client.get(f"/api/transactions/{spent['id']}").json()["amount"] == -100_000


def test_a_bad_scheduled_request_is_refused_like_any_other(client: TestClient) -> None:
    for payload in (
        {"funds": [fund("A", 5000), fund("B", 4000)], "effective_from": "2026-12-01"},
        {"template_key": "tidak_ada", "effective_from": "2026-12-01"},
        {"funds": NEW_FUNDS, "effective_from": "2026-12-15"},
    ):
        response = client.post("/api/strategies", json=payload)
        assert response.status_code == 422, payload
    assert _active(client)["scheduled"] is None


# --- below the API ----------------------------------------------------------------------


def test_apply_due_waits_for_the_month(seeded: Session) -> None:
    data = StrategyCreate(template_key="sederhana", effective_from=DECEMBER)
    current = save_strategy(seeded, data, today=TODAY)
    assert current.template_key == "tiga_warna_uang"
    waiting = scheduled_strategy(seeded, today=TODAY)
    assert waiting is not None and waiting.effective_from == DECEMBER
    assert [item.key for item in waiting.funds] == ["harian", "simpanan", "lain"]

    assert apply_due(seeded, dt.date(2026, 11, 30)) is False
    assert seeded.scalar(select(Category.fund_key).where(Category.fund_key == "harian")) is None
    assert apply_due(seeded, DECEMBER) is True
    assert apply_due(seeded, DECEMBER) is False
    newest = seeded.scalars(
        select(AllocationStrategy).where(AllocationStrategy.is_active.is_(True))
    ).one()
    assert newest.template_key == "sederhana"
    assert newest.effective_from == DECEMBER
    assert scheduled_strategy(seeded, today=DECEMBER) is None


def test_cancel_below_the_api(seeded: Session) -> None:
    assert cancel_scheduled(seeded) is False
    save_strategy(
        seeded, StrategyCreate(template_key="sederhana", effective_from=DECEMBER), today=TODAY
    )
    assert cancel_scheduled(seeded) is True
    assert apply_due(seeded, DECEMBER) is False
    assert seeded.scalars(select(AllocationStrategy)).one().template_key == "tiga_warna_uang"
