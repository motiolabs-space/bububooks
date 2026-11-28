"""Income allocations and expense funds stay consistent with the transactions."""

import datetime as dt
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from bububook.core.settings import Settings
from bububook.main import create_app
from bububook.models import IncomeAllocation, Transaction
from bububook.models.enums import TransactionType
from bububook.services.ledger import sync_ledger
from tests.import_fixtures import SIMPLE_CSV
from tests.ledger_fixtures import (
    category_id,
    expense,
    funds_of,
    income,
    pin_today,
    record,
    save_strategy,
    split_of,
)
from tests.local_client import local_client

DEFAULT_SPLIT = {"emas": 1_000_000, "merah": 6_000_000, "biru": 2_000_000, "hijau": 1_000_000}


@pytest.fixture(autouse=True)
def _today(client: TestClient) -> None:
    pin_today(client)


def _fund_ids(client: TestClient) -> dict[str, int]:
    return {
        item["key"]: item["id"] for item in client.get("/api/strategies/active").json()["funds"]
    }


def _session(client: TestClient) -> Session:
    session: Session = client.app.state.session_factory()  # type: ignore[attr-defined]
    return session


def _check_every_income_is_allocated(client: TestClient) -> int:
    """Each pemasukan has one row per fund that totals its amount. Returns the income count."""
    with _session(client) as session:
        incomes = session.execute(
            select(Transaction.id, Transaction.amount).where(
                Transaction.type == TransactionType.PEMASUKAN
            )
        ).all()
        for income_id, amount in incomes:
            rows = session.scalars(
                select(IncomeAllocation).where(IncomeAllocation.transaction_id == income_id)
            ).all()
            assert len(rows) == 4, income_id
            assert sum(row.amount for row in rows) == amount
        orphans = session.scalar(
            select(func.count())
            .select_from(IncomeAllocation)
            .join(Transaction, Transaction.id == IncomeAllocation.transaction_id)
            .where(Transaction.type != TransactionType.PEMASUKAN)
        )
        assert orphans == 0
        return len(incomes)


# --- split --------------------------------------------------------------------------------


def test_an_income_is_split_when_it_is_recorded(client: TestClient) -> None:
    row = income(client, 10_000_000, "2026-11-01", description="Gaji November", category="Gaji")
    assert row["amount"] == 10_000_000
    assert row["fund_id"] is None
    assert split_of(client, row["id"]) == DEFAULT_SPLIT
    body = client.get(f"/api/transactions/{row['id']}/allocation").json()
    assert body["is_override"] is False
    # Emas is shown first.
    assert [share["fund_key"] for share in body["allocations"]] == [
        "emas",
        "merah",
        "biru",
        "hijau",
    ]
    assert body["allocations"][0]["fund_name"] == "Uang Emas"


def test_the_rounding_remainder_goes_to_emas(client: TestClient) -> None:
    row = income(client, 999, "2026-11-01")
    assert split_of(client, row["id"]) == {"emas": 102, "merah": 599, "biru": 199, "hijau": 99}
    odd = income(client, 10_001, "2026-11-01")
    assert split_of(client, odd["id"]) == {"emas": 1001, "merah": 6000, "biru": 2000, "hijau": 1000}


def test_amounts_must_be_whole_positive_rupiah(client: TestClient) -> None:
    for amount in (0, -5, 1000.5, "1000", 10**14, None):
        response = client.post(
            "/api/transactions", json={"type": "pemasukan", "amount": amount, "date": "2026-11-01"}
        )
        assert response.status_code == 422, amount


# --- override --------------------------------------------------------------------------------


def test_a_single_income_can_get_its_own_split(client: TestClient) -> None:
    bonus = income(client, 5_000_000, "2026-11-10", description="Bonus")
    response = client.put(
        f"/api/transactions/{bonus['id']}/allocation",
        json={"allocations": [{"fund_key": "biru", "amount": 5_000_000}]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["is_override"] is True
    assert split_of(client, bonus["id"]) == {"emas": 0, "merah": 0, "biru": 5_000_000, "hijau": 0}
    assert funds_of(client, "2026-11")["biru"]["allocated"] == 5_000_000

    reset = client.delete(f"/api/transactions/{bonus['id']}/allocation")
    assert reset.status_code == 200
    assert reset.json()["is_override"] is False
    assert split_of(client, bonus["id"]) == {
        "emas": 500_000,
        "merah": 3_000_000,
        "biru": 1_000_000,
        "hijau": 500_000,
    }


@pytest.mark.parametrize(
    "allocations",
    [
        [{"fund_key": "biru", "amount": 4_999_999}],
        [{"fund_key": "biru", "amount": 5_000_001}],
        [{"fund_key": "biru", "amount": 2_500_000}, {"fund_key": "merah", "amount": 2_499_999}],
        [{"fund_key": "biru", "amount": 2_500_000}, {"fund_key": "biru", "amount": 2_500_000}],
        [{"fund_key": "harian", "amount": 5_000_000}],
        [{"fund_key": "biru", "amount": 6_000_000}, {"fund_key": "merah", "amount": -1_000_000}],
        [{"fund_key": "biru", "amount": 5_000_000.0}],
        [],
    ],
)
def test_an_override_must_total_the_income_exactly(
    client: TestClient, allocations: list[dict[str, Any]]
) -> None:
    bonus = income(client, 5_000_000, "2026-11-10")
    response = client.put(
        f"/api/transactions/{bonus['id']}/allocation", json={"allocations": allocations}
    )
    assert response.status_code == 422
    # The automatic split is still there.
    assert split_of(client, bonus["id"])["merah"] == 3_000_000


def test_an_override_can_be_given_when_recording(client: TestClient) -> None:
    row = income(
        client,
        750_000,
        "2026-11-10",
        allocations=[
            {"fund_key": "hijau", "amount": 700_000},
            {"fund_key": "emas", "amount": 50_000},
        ],
    )
    assert split_of(client, row["id"]) == {"emas": 50_000, "merah": 0, "biru": 0, "hijau": 700_000}
    bad = client.post(
        "/api/transactions",
        json={
            "type": "pemasukan",
            "amount": 750_000,
            "date": "2026-11-10",
            "allocations": [{"fund_key": "hijau", "amount": 1}],
        },
    )
    assert bad.status_code == 422
    # The refused income was not stored.
    assert client.get("/api/transactions").json()["total"] == 1


def test_only_incomes_have_a_split(client: TestClient) -> None:
    spent = expense(client, 25_000, "2026-11-02")
    assert split_of(client, spent["id"]) == {}
    response = client.put(
        f"/api/transactions/{spent['id']}/allocation",
        json={"allocations": [{"fund_key": "biru", "amount": 25_000}]},
    )
    assert response.status_code == 422
    assert (
        client.put(
            "/api/transactions/99999/allocation",
            json={"allocations": [{"fund_key": "biru", "amount": 1}]},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/transactions/{spent['id']}/allocation").status_code == 422


# --- edits keep the ledger consistent ---------------------------------------------------------


def test_changing_the_amount_splits_the_income_again(client: TestClient) -> None:
    row = income(client, 10_000_000, "2026-11-01")
    edited = client.patch(f"/api/transactions/{row['id']}", json={"amount": 2_000_000})
    assert edited.status_code == 200
    assert edited.json()["amount"] == 2_000_000
    assert split_of(client, row["id"]) == {
        "emas": 200_000,
        "merah": 1_200_000,
        "biru": 400_000,
        "hijau": 200_000,
    }
    _check_every_income_is_allocated(client)


def test_an_override_that_no_longer_totals_gives_way_to_the_automatic_split(
    client: TestClient,
) -> None:
    row = income(client, 1_000_000, "2026-11-01")
    override = {"allocations": [{"fund_key": "emas", "amount": 1_000_000}]}
    assert client.put(f"/api/transactions/{row['id']}/allocation", json=override).status_code == 200
    # A new date under the same strategy keeps the hand-made split.
    client.patch(f"/api/transactions/{row['id']}", json={"date": "2026-11-15"})
    assert split_of(client, row["id"])["emas"] == 1_000_000
    client.patch(f"/api/transactions/{row['id']}", json={"description": "Bonus", "scope": "bisnis"})
    assert split_of(client, row["id"])["emas"] == 1_000_000
    # A new amount cannot keep it.
    client.patch(f"/api/transactions/{row['id']}", json={"amount": 2_000_000})
    body = client.get(f"/api/transactions/{row['id']}/allocation").json()
    assert body["is_override"] is False
    assert split_of(client, row["id"])["emas"] == 200_000


def test_moving_an_income_to_another_strategy_version_uses_that_version(
    client: TestClient,
) -> None:
    save_strategy(client, template_key="sederhana")  # from 2026-11-01
    row = income(client, 1_000_000, "2026-11-05")
    assert split_of(client, row["id"]) == {"harian": 600_000, "simpanan": 200_000, "lain": 200_000}
    client.patch(f"/api/transactions/{row['id']}", json={"date": "2026-10-05"})
    assert split_of(client, row["id"]) == {
        "emas": 100_000,
        "merah": 600_000,
        "biru": 200_000,
        "hijau": 100_000,
    }


def test_changing_the_type_moves_the_row_between_allocations_and_funds(client: TestClient) -> None:
    funds = _fund_ids(client)
    row = income(client, 500_000, "2026-11-03", category="Gaji")
    as_expense = client.patch(f"/api/transactions/{row['id']}", json={"type": "pengeluaran"})
    assert as_expense.status_code == 200
    body = as_expense.json()
    assert body["amount"] == -500_000
    # An income category does not fit an expense, so the row is uncategorized again and
    # draws from the fund with the largest share.
    assert body["category_id"] is None
    assert body["fund_id"] == funds["merah"]
    assert split_of(client, row["id"]) == {}

    back = client.patch(f"/api/transactions/{row['id']}", json={"type": "pemasukan"}).json()
    assert (back["amount"], back["fund_id"]) == (500_000, None)
    assert sum(split_of(client, row["id"]).values()) == 500_000

    moved = client.patch(f"/api/transactions/{row['id']}", json={"type": "transfer"}).json()
    assert (moved["amount"], moved["fund_id"]) == (500_000, None)
    assert split_of(client, row["id"]) == {}
    _check_every_income_is_allocated(client)


def test_deleting_an_income_removes_its_allocations(client: TestClient) -> None:
    keep = income(client, 1_000_000, "2026-11-01")
    gone = income(client, 4_000_000, "2026-11-02")
    assert funds_of(client, "2026-11")["merah"]["allocated"] == 3_000_000
    assert client.delete(f"/api/transactions/{gone['id']}").status_code == 204
    assert client.get(f"/api/transactions/{gone['id']}").status_code == 404
    assert client.delete(f"/api/transactions/{gone['id']}").status_code == 404
    assert funds_of(client, "2026-11")["merah"]["allocated"] == 600_000
    with _session(client) as session:
        left = session.scalars(select(IncomeAllocation.transaction_id).distinct()).all()
    assert left == [keep["id"]]


# --- expenses and deposits --------------------------------------------------------------------


def test_an_expense_draws_from_the_fund_of_its_category(client: TestClient) -> None:
    funds = _fund_ids(client)
    food = expense(client, 50_000, "2026-11-02", description="Makan siang")
    assert food["amount"] == -50_000
    assert (food["fund_id"], food["categorized_by"]) == (funds["merah"], "user")
    school = expense(client, 300_000, "2026-11-02", category="Kursus & Buku")
    assert school["fund_id"] == funds["biru"]
    alms = expense(client, 20_000, "2026-11-02", category="Sedekah", is_emergency=True)
    assert alms["fund_id"] == funds["emas"]
    assert alms["is_emergency"] is True
    plain = record(client, "pengeluaran", 7_000, "2026-11-02")
    # No category given: it is parked in the fallback category at once (E2E round 2, C2).
    assert plain["category_id"] == category_id(client, "Lainnya")
    assert (plain["categorized_by"], plain["fund_id"]) == (None, funds["merah"])

    # A new category moves the expense to the other fund.
    moved = client.patch(
        f"/api/transactions/{food['id']}", json={"category_id": category_id(client, "Asuransi")}
    ).json()
    assert moved["fund_id"] == funds["hijau"]
    summary = funds_of(client, "2026-11")
    assert summary["hijau"]["used"] == 50_000
    assert summary["merah"]["used"] == 7_000
    cleared = client.patch(f"/api/transactions/{food['id']}", json={"category_id": None}).json()
    assert cleared["fund_id"] == funds["merah"]


def test_a_deposit_is_recorded_against_its_fund(client: TestClient) -> None:
    funds = _fund_ids(client)
    deposit = record(client, "setoran", 400_000, "2026-11-04", fund_key="biru")
    assert (deposit["amount"], deposit["fund_id"]) == (-400_000, funds["biru"])
    assert funds_of(client, "2026-11")["biru"]["used"] == 400_000
    moved = client.patch(f"/api/transactions/{deposit['id']}", json={"fund_key": "hijau"}).json()
    assert moved["fund_id"] == funds["hijau"]
    for payload in (
        {"type": "setoran", "amount": 1000, "date": "2026-11-04"},
        {"type": "setoran", "amount": 1000, "date": "2026-11-04", "fund_key": "harian"},
        {"type": "setoran", "amount": 1000, "date": "2026-11-04", "life_plan_id": 999},
        {"type": "pengeluaran", "amount": 1000, "date": "2026-11-04", "fund_key": "biru"},
        {"type": "pengeluaran", "amount": 1000, "date": "2026-11-04", "direction": "in"},
        {"type": "pengeluaran", "amount": 1000, "date": "2026-11-04", "category_id": 99999},
        {"type": "pengeluaran", "amount": 1000, "date": "2026-11-04", "account_id": 99999},
        {"type": "pengeluaran", "amount": 1000, "date": "1800-01-01"},
        {
            "type": "pengeluaran",
            "amount": 1000,
            "date": "2026-11-04",
            "allocations": [{"fund_key": "biru", "amount": 1000}],
        },
        {
            "type": "pengeluaran",
            "amount": 1000,
            "date": "2026-11-04",
            "category_id": category_id(client, "Gaji"),
        },
    ):
        assert client.post("/api/transactions", json=payload).status_code == 422, payload
    assert (
        client.patch(
            f"/api/transactions/{deposit['id']}", json={"type": "pengeluaran", "fund_key": "biru"}
        ).status_code
        == 422
    )


def test_a_transfer_touches_no_fund(client: TestClient) -> None:
    out = record(client, "transfer", 100_000, "2026-11-05", category="Tarik Tunai")
    incoming = record(client, "transfer", 100_000, "2026-11-05", direction="in")
    assert (out["amount"], out["fund_id"]) == (-100_000, None)
    assert (incoming["amount"], incoming["fund_id"]) == (100_000, None)
    summary = funds_of(client, "2026-11")
    assert all(item["used"] == 0 and item["allocated"] == 0 for item in summary.values())
    # The direction holds when only the amount changes.
    edited = client.patch(f"/api/transactions/{incoming['id']}", json={"amount": 250_000}).json()
    assert edited["amount"] == 250_000


def test_two_equal_records_by_hand_are_both_kept(client: TestClient) -> None:
    first = expense(client, 15_000, "2026-11-06", description="Kopi")
    second = expense(client, 15_000, "2026-11-06", description="Kopi")
    assert first["id"] != second["id"]
    assert client.get("/api/transactions").json()["total"] == 2


# --- imported and existing rows ---------------------------------------------------------------


def test_imported_incomes_are_allocated_and_expenses_get_a_fund(client: TestClient) -> None:
    response = client.post("/api/imports", files={"file": ("mutasi.csv", SIMPLE_CSV.encode())})
    assert response.status_code == 201, response.text
    assert _check_every_income_is_allocated(client) >= 1
    items = client.get("/api/transactions", params={"limit": 500}).json()["items"]
    expenses = [item for item in items if item["type"] == "pengeluaran"]
    assert expenses
    assert all(item["fund_id"] is not None for item in expenses)
    assert all(item["fund_id"] is None for item in items if item["type"] == "pemasukan")


def test_rows_from_before_this_phase_are_backfilled_at_start(settings: Settings) -> None:
    with local_client(create_app(settings)) as first, _session(first) as session:
        for number, amount in enumerate((3_000_000, -45_000, 1_234_567, -9_000)):
            session.add(
                Transaction(
                    date=dt.date(2025, 6, 1 + number),
                    type=(TransactionType.PEMASUKAN if amount > 0 else TransactionType.PENGELUARAN),
                    amount=amount,
                    description=f"lama {number}",
                    dedup_hash=f"old-{number}",
                )
            )
        session.commit()
        assert session.scalar(select(func.count()).select_from(IncomeAllocation)) == 0
    with local_client(create_app(settings)) as second:
        assert _check_every_income_is_allocated(second) == 2
        items = second.get("/api/transactions").json()["items"]
        merah = _fund_ids(second)["merah"]
        assert all(item["fund_id"] == merah for item in items if item["type"] == "pengeluaran")
        summary = funds_of(second, "2025-06")
        assert summary["merah"]["used"] == 54_000
        assert sum(item["allocated"] for item in summary.values()) == 4_234_567


def test_sync_is_safe_to_repeat_and_never_touches_an_override(client: TestClient) -> None:
    row = income(client, 1_000_000, "2026-11-01")
    client.put(
        f"/api/transactions/{row['id']}/allocation",
        json={"allocations": [{"fund_key": "hijau", "amount": 1_000_000}]},
    )
    spent = expense(client, 10_000, "2026-11-02", category="Zakat")
    with _session(client) as session:
        first = sync_ledger(session)
        second = sync_ledger(session)
    assert (first.incomes_allocated, first.expenses_stamped) == (0, 0)
    assert (second.incomes_allocated, second.expenses_stamped) == (0, 0)
    assert split_of(client, row["id"])["hijau"] == 1_000_000
    assert client.get(f"/api/transactions/{spent['id']}").json()["fund_id"] == spent["fund_id"]


def test_a_rule_that_recategorizes_moves_the_expense_to_the_new_fund(client: TestClient) -> None:
    funds = _fund_ids(client)
    row = record(client, "pengeluaran", 80_000, "2026-11-07", description="Yayasan Contoh Peduli")
    assert row["fund_id"] == funds["merah"]
    created = client.post(
        "/api/rules",
        json={"pattern": "yayasan contoh", "category_id": category_id(client, "Sedekah")},
    )
    assert created.status_code == 201, created.text
    after = client.get(f"/api/transactions/{row['id']}").json()
    assert after["category_id"] == category_id(client, "Sedekah")
    assert after["fund_id"] == funds["emas"]
