"""Life plans: required monthly saving, badge, contributions, and fund warnings."""

import datetime as dt
from typing import Any

import pytest
from fastapi.testclient import TestClient

from bububook.models import LifePlan
from bububook.services.plans import (
    PlanBadge,
    badge_for,
    expected_saved,
    full_months_between,
    months_between,
    required_monthly_saving,
)
from tests.ledger_fixtures import TODAY, funds_of, income, pin_today, record, save_strategy

D = dt.date


@pytest.fixture(autouse=True)
def _today(client: TestClient) -> None:
    pin_today(client)


def _plan(client: TestClient, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Dana Darurat",
        "target_amount": 12_000_000,
        "target_date": "2027-11-19",
        "fund_key": "hijau",
        **extra,
    }
    response = client.post("/api/life-plans", json=payload)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def _created_on(client: TestClient, plan_id: int, day: dt.date) -> None:
    """The plan line starts on the day the plan was made: pin it, whatever the real date is."""
    with client.app.state.session_factory() as session:  # type: ignore[attr-defined]
        plan = session.get(LifePlan, plan_id)
        # Noon UTC: the same calendar day wherever the tests run.
        plan.created_at = dt.datetime(day.year, day.month, day.day, 12, tzinfo=dt.UTC)
        session.commit()


# --- math --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (D(2026, 11, 19), D(2027, 11, 19), 12),
        (D(2026, 11, 19), D(2026, 12, 19), 1),
        (D(2026, 11, 19), D(2026, 12, 20), 2),  # a month and a day rounds up
        (D(2026, 11, 19), D(2026, 12, 1), 1),
        (D(2026, 11, 19), D(2026, 11, 30), 1),
        (D(2026, 11, 19), D(2026, 11, 19), 0),
        (D(2026, 11, 19), D(2026, 11, 1), 0),
        (D(2026, 11, 19), D(2026, 10, 25), 0),
        (D(2026, 11, 19), D(2026, 10, 19), -1),
        (D(2026, 11, 19), D(2025, 11, 19), -12),
        (D(2026, 1, 31), D(2026, 2, 28), 1),
        (D(2026, 12, 31), D(2027, 1, 1), 1),
    ],
)
def test_months_between_rounds_up(start: dt.date, end: dt.date, expected: int) -> None:
    assert months_between(start, end) == expected


def test_full_months_between_rounds_down() -> None:
    assert full_months_between(D(2026, 1, 15), D(2026, 4, 15)) == 3
    assert full_months_between(D(2026, 1, 15), D(2026, 4, 14)) == 2
    assert full_months_between(D(2026, 1, 15), D(2026, 1, 20)) == 0
    assert full_months_between(D(2026, 4, 15), D(2026, 1, 15)) == 0


@pytest.mark.parametrize(
    ("target", "saved", "target_date", "expected"),
    [
        (12_000_000, 0, D(2027, 11, 19), 1_000_000),
        (10_000_000, 0, D(2027, 11, 19), 833_334),  # rounded up so the target is reached
        (10_000_000, 1, D(2027, 11, 19), 833_334),
        (10_000_000, 4, D(2027, 11, 19), 833_333),
        (1_000, 0, D(2027, 2, 19), 334),
        (5, 0, D(2027, 11, 19), 1),
        (12_000_000, 6_000_000, D(2027, 5, 19), 1_000_000),
        (12_000_000, 0, D(2026, 12, 19), 12_000_000),
        (12_000_000, 0, D(2026, 11, 25), 12_000_000),  # less than a month left
        # No month left: everything still missing is due now.
        (12_000_000, 2_000_000, D(2026, 11, 19), 10_000_000),
        (12_000_000, 2_000_000, D(2026, 10, 1), 10_000_000),
        (12_000_000, 2_000_000, D(2020, 1, 1), 10_000_000),
        # Target reached or passed: nothing more is required.
        (12_000_000, 12_000_000, D(2027, 11, 19), 0),
        (12_000_000, 15_000_000, D(2027, 11, 19), 0),
        (12_000_000, 12_000_000, D(2020, 1, 1), 0),
    ],
)
def test_required_monthly_saving(
    target: int, saved: int, target_date: dt.date, expected: int
) -> None:
    required = required_monthly_saving(target, saved, target_date, TODAY)
    assert required == expected
    assert isinstance(required, int)
    months = max(months_between(TODAY, target_date), 1)
    # Paying it every remaining month reaches the target, and one rupiah less would not.
    if saved < target:
        assert saved + required * months >= target
        assert saved + (required - 1) * months < target


def test_expected_saved_and_badge() -> None:
    start, target_date = D(2026, 1, 10), D(2026, 11, 10)  # ten months for Rp10.000.000
    assert expected_saved(10_000_000, start, target_date, D(2026, 1, 20)) == 0
    assert expected_saved(10_000_000, start, target_date, D(2026, 4, 10)) == 3_000_000
    assert expected_saved(10_000_000, start, target_date, D(2026, 12, 25)) == 10_000_000
    today = D(2026, 4, 10)
    assert badge_for(10_000_000, 3_000_000, start, target_date, today) == PlanBadge.ON_TRACK
    assert badge_for(10_000_000, 2_999_999, start, target_date, today) == PlanBadge.BEHIND
    assert badge_for(10_000_000, 10_000_000, start, target_date, today) == PlanBadge.REACHED
    assert badge_for(10_000_000, 9_999_999, start, target_date, D(2026, 11, 11)) == PlanBadge.BEHIND
    # A plan made today for today is not behind yet.
    assert badge_for(10, 0, today, today, today) == PlanBadge.ON_TRACK


# --- API --------------------------------------------------------------------------------


def test_create_and_read_a_plan(client: TestClient) -> None:
    plan = _plan(client, priority=2)
    assert plan["status"] == "active"
    assert plan["saved_amount"] == 0
    assert plan["remaining_amount"] == 12_000_000
    assert plan["months_remaining"] == 12
    assert plan["required_monthly"] == 1_000_000
    assert plan["progress_bp"] == 0
    assert plan["badge"] == "sesuai_rencana"
    assert plan["is_overdue"] is False
    listed = client.get("/api/life-plans").json()
    assert [item["id"] for item in listed["items"]] == [plan["id"]]
    assert client.get("/api/life-plans/999").status_code == 404


def test_plans_with_no_months_left_or_already_reached(client: TestClient) -> None:
    due = _plan(client, name="Liburan", target_date="2026-11-19", saved_amount=500_000)
    assert (due["months_remaining"], due["required_monthly"]) == (0, 11_500_000)
    assert (due["is_overdue"], due["badge"]) == (True, "sesuai_rencana")
    late = _plan(client, name="Menikah", target_date="2025-01-01")
    assert (late["months_remaining"], late["required_monthly"]) == (0, 12_000_000)
    assert (late["is_overdue"], late["badge"]) == (True, "tertinggal")
    done = _plan(client, name="Kuliah S2", saved_amount=12_000_000)
    assert (done["required_monthly"], done["remaining_amount"]) == (0, 0)
    assert (done["status"], done["badge"], done["progress_bp"]) == ("achieved", "tercapai", 10_000)
    over = _plan(client, name="Laptop", saved_amount=20_000_000)
    assert (over["required_monthly"], over["remaining_amount"], over["progress_bp"]) == (
        0,
        0,
        10_000,
    )


def test_invalid_plans(client: TestClient) -> None:
    base = {
        "name": "Rencana",
        "target_amount": 1_000_000,
        "target_date": "2027-01-01",
        "fund_key": "biru",
    }
    for change in (
        {"target_amount": 0},
        {"target_amount": -1},
        {"target_amount": 1000.5},
        {"saved_amount": -1},
        {"fund_key": "harian"},
        {"name": ""},
        {"target_date": "bukan tanggal"},
        {"target_date": "3500-01-01"},
        {"priority": -1},
    ):
        assert client.post("/api/life-plans", json={**base, **change}).status_code == 422, change
    plan = _plan(client)
    changes: list[dict[str, Any]] = [
        {"target_amount": None},
        {"fund_key": "harian"},
        {"status": "selesai"},
    ]
    for change in changes:
        response = client.patch(f"/api/life-plans/{plan['id']}", json=change)
        assert response.status_code == 422, change
    assert client.patch("/api/life-plans/999", json={"name": "x"}).status_code == 404


def test_update_a_plan(client: TestClient) -> None:
    plan = _plan(client)
    edited = client.patch(
        f"/api/life-plans/{plan['id']}",
        json={"target_amount": 6_000_000, "saved_amount": 3_000_000, "fund_key": "biru"},
    ).json()
    assert (edited["required_monthly"], edited["fund_key"]) == (250_000, "biru")
    assert edited["progress_bp"] == 5000
    reached = client.patch(f"/api/life-plans/{plan['id']}", json={"saved_amount": 6_000_000})
    assert reached.json()["status"] == "achieved"
    reopened = client.patch(f"/api/life-plans/{plan['id']}", json={"target_amount": 9_000_000})
    assert reopened.json()["status"] == "active"
    archived = client.patch(f"/api/life-plans/{plan['id']}", json={"status": "archived"}).json()
    assert archived["status"] == "archived"


def test_a_contribution_is_a_deposit_from_the_fund_of_the_plan(client: TestClient) -> None:
    income(client, 10_000_000, "2026-11-01")
    plan = _plan(client)
    response = client.post(f"/api/life-plans/{plan['id']}/contributions", json={"amount": 750_000})
    assert response.status_code == 201, response.text
    body = response.json()
    deposit = body["transaction"]
    assert (deposit["type"], deposit["amount"], deposit["date"]) == (
        "setoran",
        -750_000,
        "2026-11-19",
    )
    assert deposit["life_plan_id"] == plan["id"]
    assert deposit["description"] == "Setoran Dana Darurat"
    funds = {
        item["id"]: item["key"] for item in client.get("/api/strategies/active").json()["funds"]
    }
    assert funds[deposit["fund_id"]] == "hijau"
    assert body["plan"]["saved_amount"] == 750_000
    assert body["plan"]["required_monthly"] == 937_500
    assert body["plan"]["progress_bp"] == 625
    # The money left Uang Hijau.
    hijau = funds_of(client, "2026-11")["hijau"]
    assert (hijau["allocated"], hijau["used"], hijau["remaining"]) == (1_000_000, 750_000, 250_000)

    # Editing or deleting the deposit keeps the plan in step.
    client.patch(f"/api/transactions/{deposit['id']}", json={"amount": 1_000_000})
    assert client.get(f"/api/life-plans/{plan['id']}").json()["saved_amount"] == 1_000_000
    assert (
        client.patch(f"/api/transactions/{deposit['id']}", json={"fund_key": "biru"}).status_code
        == 422
    )
    assert client.delete(f"/api/transactions/{deposit['id']}").status_code == 204
    after = client.get(f"/api/life-plans/{plan['id']}").json()
    assert (after["saved_amount"], after["required_monthly"]) == (0, 1_000_000)
    assert funds_of(client, "2026-11")["hijau"]["used"] == 0


def test_contributions_complete_a_plan_and_bad_ones_are_refused(client: TestClient) -> None:
    plan = _plan(client, target_amount=1_000_000)
    for payload in (
        {"amount": 0},
        {"amount": -5},
        {"amount": 10.5},
        {},
        {"amount": 5, "date": "x"},
    ):
        response = client.post(f"/api/life-plans/{plan['id']}/contributions", json=payload)
        assert response.status_code == 422, payload
    assert client.post("/api/life-plans/999/contributions", json={"amount": 5}).status_code == 404
    paid = client.post(
        f"/api/life-plans/{plan['id']}/contributions",
        json={"amount": 1_000_000, "date": "2026-11-10", "description": "Lunas"},
    ).json()
    assert (paid["plan"]["status"], paid["plan"]["badge"]) == ("achieved", "tercapai")
    assert paid["transaction"]["description"] == "Lunas"
    # Turning the deposit into an expense gives the money back to the plan.
    changed = client.patch(
        f"/api/transactions/{paid['transaction']['id']}", json={"type": "pengeluaran"}
    ).json()
    assert changed["life_plan_id"] is None
    reopened = client.get(f"/api/life-plans/{plan['id']}").json()
    assert (reopened["saved_amount"], reopened["status"]) == (0, "active")
    client.patch(f"/api/life-plans/{plan['id']}", json={"status": "archived"})
    assert (
        client.post(f"/api/life-plans/{plan['id']}/contributions", json={"amount": 5}).status_code
        == 422
    )


def test_plan_detail_has_planned_against_actual_and_a_checklist(client: TestClient) -> None:
    plan = _plan(client, target_amount=3_000_000, target_date="2027-01-31")
    _created_on(client, plan["id"], dt.date(2026, 11, 19))
    client.post(
        f"/api/life-plans/{plan['id']}/contributions",
        json={"amount": 400_000, "date": "2026-11-05"},
    )
    client.post(
        f"/api/life-plans/{plan['id']}/contributions",
        json={"amount": 100_000, "date": "2026-11-18"},
    )
    detail = client.get(f"/api/life-plans/{plan['id']}").json()
    assert detail["saved_amount"] == 500_000
    assert [month["month"] for month in detail["months"]] == ["2026-11", "2026-12", "2027-01"]
    assert [month["planned_cumulative"] for month in detail["months"]] == [
        1_000_000,
        2_000_000,
        3_000_000,
    ]
    assert [month["contributed"] for month in detail["months"]] == [500_000, 0, 0]
    assert [month["state"] for month in detail["months"]] == ["done", "upcoming", "upcoming"]
    assert [month["actual_cumulative"] for month in detail["months"]] == [500_000, None, None]

    # Two months later: December was missed, January is still open.
    pin_today(client, dt.date(2027, 1, 10))
    later = client.get(f"/api/life-plans/{plan['id']}").json()
    assert [month["state"] for month in later["months"]] == ["done", "missed", "pending"]
    assert [month["actual_cumulative"] for month in later["months"]] == [500_000, 500_000, 500_000]
    assert later["months_remaining"] == 1
    assert later["required_monthly"] == 2_500_000
    assert later["badge"] == "tertinggal"


def test_warning_when_plans_need_more_than_the_fund_receives(client: TestClient) -> None:
    _plan(client, name="Dana Darurat", target_amount=12_000_000)  # Rp1.000.000 a month
    _plan(client, name="Asuransi", target_amount=6_000_000)  # Rp500.000 a month
    _plan(client, name="Kuliah", target_amount=6_000_000, fund_key="biru")
    # No income yet: nothing to compare with.
    assert client.get("/api/life-plans").json()["fund_warnings"] == []

    income(client, 10_000_000, "2026-10-25")  # last month counts until this month has income
    warnings = client.get("/api/life-plans").json()["fund_warnings"]
    assert warnings == [
        {
            "fund_key": "hijau",
            "required_total": 1_500_000,
            "monthly_allocation": 1_000_000,
            "basis_month": "2026-10",
            "fund_percent": 1000,
            "basis_income": 10_000_000,
        }
    ]
    income(client, 15_000_000, "2026-11-01")  # Uang Hijau now receives exactly Rp1.500.000
    assert client.get("/api/life-plans").json()["fund_warnings"] == []
    income(
        client, 1_000_000, "2026-11-02", allocations=[{"fund_key": "merah", "amount": 1_000_000}]
    )
    assert client.get("/api/life-plans").json()["fund_warnings"] == []
    # An archived plan no longer counts.
    _plan(client, name="Mobil", target_amount=24_000_000)
    assert [w["fund_key"] for w in client.get("/api/life-plans").json()["fund_warnings"]] == [
        "hijau"
    ]
    mobil = client.get("/api/life-plans").json()["items"][-1]
    client.patch(f"/api/life-plans/{mobil['id']}", json={"status": "archived"})
    assert client.get("/api/life-plans").json()["fund_warnings"] == []


def test_the_warning_uses_the_planned_share_not_what_one_bonus_was_sent_to(
    client: TestClient,
) -> None:
    # E2E finding B7. Uang Hijau gets 10%; its plans need Rp3.500.000 a month.
    _plan(client, name="Dana Darurat", target_amount=42_000_000)
    income(client, 10_000_000, "2026-11-01")
    before = client.get("/api/life-plans").json()["fund_warnings"]
    assert [(w["fund_key"], w["monthly_allocation"]) for w in before] == [("hijau", 1_000_000)]

    # A bonus sent whole to Uang Hijau: the fund really received Rp21.000.000 this
    # month, but its share of a month's income is still 10%.
    income(
        client, 20_000_000, "2026-11-05", allocations=[{"fund_key": "hijau", "amount": 20_000_000}]
    )
    assert client.get("/api/life-plans").json()["fund_warnings"] == [
        {
            "fund_key": "hijau",
            "required_total": 3_500_000,
            "monthly_allocation": 3_000_000,
            "basis_month": "2026-11",
            "fund_percent": 1000,
            "basis_income": 30_000_000,
        }
    ]
    assert client.get("/api/dashboard").json()["fund_warnings"][0]["monthly_allocation"] == (
        3_000_000
    )

    # The other way round: an income sent whole elsewhere does not shrink the share.
    income(
        client, 5_000_000, "2026-11-06", allocations=[{"fund_key": "merah", "amount": 5_000_000}]
    )
    assert client.get("/api/life-plans").json()["fund_warnings"] == []


def test_the_planned_share_is_floored_to_whole_rupiah(client: TestClient) -> None:
    _plan(client, name="Dana Darurat", target_amount=12_000_000)  # Rp1.000.000 a month
    income(client, 9_999_999, "2026-11-01")
    warning = client.get("/api/life-plans").json()["fund_warnings"][0]
    assert warning["monthly_allocation"] == 999_999
    assert isinstance(warning["monthly_allocation"], int)


def test_plans_follow_their_fund_through_a_template_switch(client: TestClient) -> None:
    plan = _plan(client)
    paid = client.post(
        f"/api/life-plans/{plan['id']}/contributions",
        json={"amount": 100_000, "date": "2026-11-03"},
    ).json()
    old = record(client, "setoran", 50_000, "2026-10-03", life_plan_id=plan["id"])
    saved = save_strategy(client, template_key="kejar_tabungan")
    keys = {item["id"]: item["key"] for item in saved["funds"]}
    assert client.get(f"/api/life-plans/{plan['id']}").json()["fund_key"] == "lain"
    moved = client.get(f"/api/transactions/{paid['transaction']['id']}").json()
    assert keys[moved["fund_id"]] == "lain"
    # The October deposit stays with the old version.
    assert client.get(f"/api/transactions/{old['id']}").json()["fund_id"] == old["fund_id"]
    assert funds_of(client, "2026-11")["lain"]["used"] == 100_000
    assert funds_of(client, "2026-10")["hijau"]["used"] == 50_000
