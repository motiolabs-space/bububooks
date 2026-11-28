"""History never changes when the strategy changes (PRD F2 customization 4).

Regression tests for the Phase 4 review: H1 (an old expense is filed again with the fund
keys of today), H2 (a fund that comes back shows Rp0 allocated), M1 (plan warning after a
strategy change), M2 (two key-changing saves in one month), M4 (a fund sent without key),
and the cases M3 lists as untested.
"""

import datetime as dt
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.import_fixtures import SIMPLE_CSV
from tests.ledger_fixtures import (
    THREE_COLORS,
    category_id,
    expense,
    fund,
    funds_of,
    income,
    pin_today,
    record,
    save_strategy,
    split_of,
)

MONTHS = ("2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06")


@pytest.fixture(autouse=True)
def _today(client: TestClient) -> None:
    pin_today(client)


def _used(client: TestClient, month: str) -> dict[str, int]:
    return {key: item["used"] for key, item in funds_of(client, month).items()}


def _fund_keys(client: TestClient) -> dict[int, str]:
    """Fund id to key, over every saved strategy version."""
    return {
        item["id"]: item["key"]
        for strategy in client.get("/api/strategies").json()
        for item in strategy["funds"]
    }


def _fund_key_of(client: TestClient, transaction_id: int) -> str:
    row = client.get(f"/api/transactions/{transaction_id}").json()
    return _fund_keys(client)[row["fund_id"]]


def _patch(client: TestClient, transaction_id: int, **changes: Any) -> dict[str, Any]:
    response = client.patch(f"/api/transactions/{transaction_id}", json=changes)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _custom_a_b(client: TestClient) -> None:
    """Strategy `a` 70 / `b` 30 for all dates, with Makanan & Minuman drawing from `b`."""
    save_strategy(
        client,
        template_key=None,
        funds=[fund("A", 7000, "a"), fund("B", 3000, "b")],
        category_fund_map={"merah": "b", "biru": "a", "hijau": "a", "emas": "a"},
        effective_from="2000-01-01",
    )


def _switch_to_c_d(client: TestClient) -> None:
    """From March 2026: `c` 70 / `d` 30, with `a` continued by `c` and `b` by `d`."""
    pin_today(client, dt.date(2026, 3, 10))
    save_strategy(
        client,
        template_key=None,
        funds=[fund("C", 7000, "c"), fund("D", 3000, "d")],
        category_fund_map={"a": "c", "b": "d"},
    )


# --- H1: the fund of an old expense ----------------------------------------------------------


def test_h1_editing_an_old_expense_after_custom_keys_changed_keeps_its_fund(
    client: TestClient,
) -> None:
    _custom_a_b(client)
    spent = expense(client, 400_000, "2026-01-15")
    assert _used(client, "2026-01") == {"a": 0, "b": 400_000}
    _switch_to_c_d(client)

    _patch(client, spent["id"], amount=400_001)
    assert _used(client, "2026-01") == {"a": 0, "b": 400_001}
    assert _fund_key_of(client, spent["id"]) == "b"
    # A new date inside the same version, and a note, change nothing either.
    _patch(client, spent["id"], date="2026-02-03", description="makan siang")
    assert _used(client, "2026-01") == {"a": 0, "b": 0}
    assert _used(client, "2026-02") == {"a": 0, "b": 400_001}


def test_h1_editing_an_old_expense_after_a_template_switch_keeps_its_fund(
    client: TestClient,
) -> None:
    zakat = expense(client, 50_000, "2026-01-15", category="Zakat")
    assert _used(client, "2026-01")["emas"] == 50_000
    pin_today(client, dt.date(2026, 3, 10))
    save_strategy(client, template_key="sederhana")

    _patch(client, zakat["id"], amount=50_001)
    january = _used(client, "2026-01")
    assert (january["emas"], january["hijau"]) == (50_001, 0)
    # A new Zakat expense dated in February is Uang Emas too, as it was in February.
    late = expense(client, 20_000, "2026-02-10", category="Zakat")
    assert _fund_key_of(client, late["id"]) == "emas"
    february = _used(client, "2026-02")
    assert (february["emas"], february["hijau"]) == (20_000, 0)
    # The same category in March draws from the fund that replaced Uang Emas.
    march = expense(client, 10_000, "2026-03-05", category="Zakat")
    assert _fund_key_of(client, march["id"]) == "lain"


def test_h1_a_back_dated_expense_uses_the_fund_its_category_had_then(client: TestClient) -> None:
    _custom_a_b(client)
    _switch_to_c_d(client)
    late = expense(client, 75_000, "2026-02-20")
    assert _fund_key_of(client, late["id"]) == "b"
    assert _used(client, "2026-02") == {"a": 0, "b": 75_000}
    # A record saved without a category is parked in the fallback category at once
    # (E2E round 2, C2) and draws from the fund that category had in February.
    plain = record(client, "pengeluaran", 5_000, "2026-02-21")
    assert plain["category_id"] == category_id(client, "Lainnya")
    assert _fund_key_of(client, plain["id"]) == "b"
    # Without any category the fallback fund of that version takes it.
    cleared = client.patch(f"/api/transactions/{plain['id']}", json={"category_id": None})
    assert cleared.status_code == 200, cleared.text
    assert _fund_key_of(client, plain["id"]) == "a"


def test_h1_moving_an_expense_between_versions_follows_the_category(client: TestClient) -> None:
    _custom_a_b(client)
    _switch_to_c_d(client)
    spent = expense(client, 30_000, "2026-03-05")
    assert _fund_key_of(client, spent["id"]) == "d"
    _patch(client, spent["id"], date="2026-02-05")
    assert _fund_key_of(client, spent["id"]) == "b"
    _patch(client, spent["id"], date="2026-03-06")
    assert _fund_key_of(client, spent["id"]) == "d"


@pytest.mark.parametrize("custom", [False, True])
def test_h1_an_old_statement_imported_after_a_change_is_filed_as_it_was(
    client: TestClient, custom: bool
) -> None:
    if custom:
        _custom_a_b(client)
    old_keys = {
        item["id"]: item["fund_key"]
        for item in client.get("/api/categories", params={"kind": "expense"}).json()
    }
    fallback = "a" if custom else "merah"
    if custom:
        _switch_to_c_d(client)
    else:
        pin_today(client, dt.date(2026, 3, 10))
        save_strategy(client, template_key="sederhana")

    # The statement is from February 2026, before the change.
    response = client.post("/api/imports", files={"file": ("mutasi.csv", SIMPLE_CSV.encode())})
    assert response.status_code == 201, response.text
    items = client.get("/api/transactions", params={"limit": 500}).json()["items"]
    expenses = [item for item in items if item["type"] == "pengeluaran"]
    assert len(expenses) == 3
    keys = _fund_keys(client)
    for item in expenses:
        assert keys[item["fund_id"]] == old_keys.get(item["category_id"], fallback), item
    february = funds_of(client, "2026-02")
    assert set(february) == ({"a", "b"} if custom else {"emas", "merah", "biru", "hijau"})
    assert sum(item["used"] for item in february.values()) == 180_000
    assert split_of(client, next(i["id"] for i in items if i["type"] == "pemasukan")).keys() == (
        february.keys()
    )


def test_h1_recategorizing_old_rows_uses_the_funds_of_their_date(client: TestClient) -> None:
    by_rule = record(
        client, "pengeluaran", 80_000, "2026-01-07", description="Yayasan Contoh Peduli"
    )
    by_hand = record(client, "pengeluaran", 40_000, "2026-01-08", description="Amplop")
    assert _used(client, "2026-01")["merah"] == 120_000
    pin_today(client, dt.date(2026, 3, 10))
    save_strategy(client, template_key="sederhana")

    # A new rule applied to existing rows.
    created = client.post(
        "/api/rules",
        json={"pattern": "yayasan contoh", "category_id": category_id(client, "Sedekah")},
    )
    assert created.status_code == 201, created.text
    assert _fund_key_of(client, by_rule["id"]) == "emas"
    # A correction by hand.
    _patch(client, by_hand["id"], category_id=category_id(client, "Zakat"))
    assert _fund_key_of(client, by_hand["id"]) == "emas"
    # A full categorization run leaves both where they are.
    assert client.post("/api/categorize", json={"mode": "all"}).status_code == 200
    january = _used(client, "2026-01")
    assert (january["emas"], january["merah"], january["hijau"]) == (120_000, 0, 0)


def test_h1_history_survives_a_return_to_a_template_used_before(client: TestClient) -> None:
    income(client, 1_000_000, "2026-01-05")
    zakat = expense(client, 50_000, "2026-01-15", category="Zakat")
    insurance = expense(client, 30_000, "2026-01-16", category="Asuransi")
    pin_today(client, dt.date(2026, 3, 10))
    save_strategy(client, template_key="sederhana")
    middle = expense(client, 7_000, "2026-03-12", category="Zakat")
    pin_today(client, dt.date(2026, 5, 10))
    save_strategy(client, template_key="tiga_warna_uang")
    before = {month: funds_of(client, month) for month in MONTHS[:4]}

    # Zakat and Asuransi both draw from Uang Hijau now, but January knows better.
    _patch(client, zakat["id"], amount=50_001)
    _patch(client, insurance["id"], amount=30_001)
    assert _fund_key_of(client, zakat["id"]) == "emas"
    assert _fund_key_of(client, insurance["id"]) == "hijau"
    # Taking the category away and giving it back ends in the same fund.
    _patch(client, zakat["id"], category_id=None)
    assert _fund_key_of(client, zakat["id"]) == "merah"
    _patch(client, zakat["id"], category_id=category_id(client, "Zakat"))
    assert _fund_key_of(client, zakat["id"]) == "emas"
    _patch(client, zakat["id"], amount=50_000)
    _patch(client, insurance["id"], amount=30_000)
    _patch(client, middle["id"], amount=7_001)
    assert _fund_key_of(client, middle["id"]) == "lain"
    _patch(client, middle["id"], amount=7_000)
    assert {month: funds_of(client, month) for month in MONTHS[:4]} == before
    # In the version of today Zakat draws from the fund the category names today.
    today = expense(client, 9_000, "2026-05-11", category="Zakat")
    assert _fund_key_of(client, today["id"]) == "hijau"


def test_h1_an_old_deposit_keeps_its_fund_when_edited(client: TestClient) -> None:
    _custom_a_b(client)
    created = client.post(
        "/api/life-plans",
        json={
            "name": "Dana Darurat",
            "target_amount": 12_000_000,
            "target_date": "2027-11-19",
            "fund_key": "b",
        },
    )
    assert created.status_code == 201, created.text
    plan = created.json()
    deposit = record(client, "setoran", 50_000, "2026-01-20", life_plan_id=plan["id"])
    loose = record(client, "setoran", 10_000, "2026-01-21", fund_key="b")
    _switch_to_c_d(client)
    assert client.get(f"/api/life-plans/{plan['id']}").json()["fund_key"] == "d"

    _patch(client, deposit["id"], amount=50_001)
    _patch(client, loose["id"], amount=10_001)
    assert _fund_key_of(client, deposit["id"]) == "b"
    assert _fund_key_of(client, loose["id"]) == "b"
    assert _used(client, "2026-01") == {"a": 0, "b": 60_002}
    # A contribution recorded today for a day in February is taken from `b` as well.
    late = client.post(
        f"/api/life-plans/{plan['id']}/contributions",
        json={"amount": 1_000, "date": "2026-02-10"},
    )
    assert late.status_code == 201, late.text
    assert _fund_key_of(client, late.json()["transaction"]["id"]) == "b"
    # Moved into March it follows the plan to the new fund, and back again.
    _patch(client, deposit["id"], date="2026-03-02")
    assert _fund_key_of(client, deposit["id"]) == "d"
    _patch(client, deposit["id"], date="2026-01-20")
    assert _fund_key_of(client, deposit["id"]) == "b"


# --- H2: allocated and used of a month, and what carries into it ----------------------------


def test_h2_a_fund_that_comes_back_is_allocated_again(client: TestClient) -> None:
    january = income(client, 1_000_000, "2026-01-05")
    pin_today(client, dt.date(2026, 3, 10))
    save_strategy(client, template_key="sederhana")
    pin_today(client, dt.date(2026, 5, 10))
    save_strategy(client, template_key="tiga_warna_uang")
    may_income = income(client, 1_000_000, "2026-05-05")

    assert split_of(client, may_income["id"]) == {
        "emas": 100_000,
        "merah": 600_000,
        "biru": 200_000,
        "hijau": 100_000,
    }
    may = funds_of(client, "2026-05")
    assert {key: item["allocated"] for key, item in may.items()} == split_of(
        client, may_income["id"]
    )
    # January's money went through Dana Lain, which continues as Uang Hijau.
    assert {key: item["carry_in"] for key, item in may.items()} == {
        "emas": 0,
        "merah": 600_000,
        "biru": 200_000,
        "hijau": 200_000,
    }
    assert may["emas"]["remaining"] == 100_000
    # The ledger page and the dashboard say the same as the split.
    ledger = client.get("/api/allocations", params={"month": "2026-05"}).json()
    assert {item["key"]: item["allocated"] for item in ledger["funds"]}["emas"] == 100_000
    pin_today(client, dt.date(2026, 5, 10))
    dashboard = client.get("/api/dashboard", params={"month": "2026-05"}).json()
    assert {item["key"]: item["allocated"] for item in dashboard["funds"]["funds"]} == split_of(
        client, may_income["id"]
    )
    # June and later: what Uang Emas received in May stays in Uang Emas.
    june = funds_of(client, "2026-06")
    assert {key: item["carry_in"] for key, item in june.items()} == {
        "emas": 100_000,
        "merah": 1_200_000,
        "biru": 400_000,
        "hijau": 300_000,
    }
    assert all(item["allocated"] == 0 for item in june.values())
    assert funds_of(client, "2026-12")["emas"]["remaining"] == 100_000
    # The months in between still show the version they were recorded with.
    assert split_of(client, january["id"])["emas"] == 100_000
    assert funds_of(client, "2026-01")["emas"]["allocated"] == 100_000
    april = funds_of(client, "2026-04")
    assert {key: item["carry_in"] for key, item in april.items()} == {
        "harian": 600_000,
        "simpanan": 200_000,
        "lain": 200_000,
    }


def test_h2_spending_from_a_fund_that_came_back_is_counted_in_it(client: TestClient) -> None:
    income(client, 1_000_000, "2026-01-05")
    expense(client, 30_000, "2026-01-10", category="Sedekah")
    pin_today(client, dt.date(2026, 3, 10))
    save_strategy(client, template_key="sederhana")
    pin_today(client, dt.date(2026, 5, 10))
    save_strategy(client, funds=THREE_COLORS, template_key="tiga_warna_uang")
    income(client, 1_000_000, "2026-05-05")
    client.patch(
        f"/api/categories/{category_id(client, 'Sedekah')}", json={"fund_key": "emas"}
    ).raise_for_status()
    expense(client, 40_000, "2026-05-06", category="Sedekah")

    may = funds_of(client, "2026-05")
    assert (may["emas"]["allocated"], may["emas"]["used"], may["emas"]["remaining"]) == (
        100_000,
        40_000,
        60_000,
    )
    assert may["hijau"]["carry_in"] == 170_000  # 200.000 from January less the 30.000 given
    assert funds_of(client, "2026-06")["emas"]["carry_in"] == 60_000
    assert funds_of(client, "2026-01")["emas"]["used"] == 30_000


def test_h2_past_months_do_not_move_under_later_changes_and_edits(client: TestClient) -> None:
    income(client, 10_000_000, "2026-01-25")
    income(client, 10_000_000, "2026-02-25")
    first = expense(client, 1_000_000, "2026-01-26")
    expense(client, 2_000_000, "2026-02-26", category="Pendidikan")
    expense(client, 150_000, "2026-02-27", category="Zakat")
    record(client, "setoran", 250_000, "2026-02-28", fund_key="biru")
    before = {month: funds_of(client, month) for month in MONTHS[:2]}
    ledger_before = client.get("/api/allocations", params={"month": "2026-02"}).json()

    pin_today(client, dt.date(2026, 3, 10))
    save_strategy(client, template_key="kejar_tabungan")
    income(client, 5_000_000, "2026-03-25")
    pin_today(client, dt.date(2026, 4, 10))
    save_strategy(
        client,
        template_key=None,
        funds=[fund("Hidup", 6000, "hidup"), fund("Masa Depan", 4000, "depan")],
        category_fund_map={"harian": "hidup", "simpanan": "depan", "lain": "depan"},
    )
    march = funds_of(client, "2026-03")
    pin_today(client, dt.date(2026, 5, 10))
    save_strategy(client, template_key="tiga_warna_uang")
    # Edits that end where they started.
    _patch(client, first["id"], amount=999)
    _patch(client, first["id"], amount=1_000_000)
    _patch(client, first["id"], date="2026-04-02")
    _patch(client, first["id"], date="2026-01-26")

    assert {month: funds_of(client, month) for month in MONTHS[:2]} == before
    assert client.get("/api/allocations", params={"month": "2026-02"}).json() == ledger_before
    assert funds_of(client, "2026-03") == march
    # Nothing is lost or made on the way through four versions.
    total = 25_000_000 - 1_000_000 - 2_000_000 - 150_000 - 250_000
    for month in ("2026-03", "2026-04", "2026-05", "2026-06"):
        assert sum(item["remaining"] for item in funds_of(client, month).values()) == total


# --- M3: reset monthly and carry over across versions ----------------------------------------


def test_a_fund_that_resets_monthly_may_be_negative_without_passing_the_debt_on(
    client: TestClient,
) -> None:
    funds = [dict(item) for item in THREE_COLORS]
    funds[1]["carry_over"] = False  # Uang Merah resets monthly
    save_strategy(client, funds=funds, effective_from="2000-01-01")
    income(client, 1_000_000, "2026-08-01")
    expense(client, 900_000, "2026-08-10")
    income(client, 1_000_000, "2026-09-01")
    expense(client, 700_000, "2026-10-05")

    august = funds_of(client, "2026-08")["merah"]
    assert (august["remaining"], august["is_negative"]) == (-300_000, True)
    september = funds_of(client, "2026-09")["merah"]
    assert (september["carry_in"], september["remaining"]) == (0, 600_000)
    october = funds_of(client, "2026-10")["merah"]
    assert (october["carry_in"], october["remaining"]) == (0, -700_000)

    # Carry over again from November, under new keys: only October comes along.
    save_strategy(client, template_key="sederhana")
    november = funds_of(client, "2026-11")
    assert november["harian"]["carry_in"] == -700_000
    assert november["simpanan"]["carry_in"] == 400_000
    assert november["lain"]["carry_in"] == 400_000
    # And the months before did not move.
    assert funds_of(client, "2026-08")["merah"] == august
    assert funds_of(client, "2026-10")["merah"] == october


# --- M1: plan warning after a strategy change ------------------------------------------------


def test_m1_the_plan_warning_compares_last_month_under_the_keys_of_today(
    client: TestClient,
) -> None:
    def plan(name: str, target: int, key: str) -> None:
        response = client.post(
            "/api/life-plans",
            json={
                "name": name,
                "target_amount": target,
                "target_date": "2027-12-10",
                "fund_key": key,
            },
        )
        assert response.status_code == 201, response.text

    income(client, 10_000_000, "2026-11-25")  # Biru 2.000.000, Hijau and Emas 1.000.000 each
    pin_today(client, dt.date(2026, 12, 10))
    plan("Kuliah", 36_000_000, "biru")  # Rp3.000.000 a month
    plan("Payung", 12_000, "hijau")  # Rp1.000 a month
    save_strategy(client, template_key="sederhana")

    # No income in December yet: November counts, under the funds that replaced its own.
    assert client.get("/api/life-plans").json()["fund_warnings"] == [
        {
            "fund_key": "simpanan",
            "required_total": 3_000_000,
            "monthly_allocation": 2_000_000,
            "basis_month": "2026-11",
            "fund_percent": 2000,
            "basis_income": 10_000_000,
        }
    ]
    dashboard = client.get("/api/dashboard").json()
    assert [item["fund_key"] for item in dashboard["fund_warnings"]] == ["simpanan"]


# --- M2: two saves in one month --------------------------------------------------------------


def test_m2_a_second_save_in_the_month_follows_the_first_map(client: TestClient) -> None:
    income(client, 1_000_000, "2026-01-05")
    expense(client, 100_000, "2026-01-06", category="Zakat")
    pin_today(client, dt.date(2026, 3, 10))
    save_strategy(
        client,
        template_key=None,
        funds=[fund("C", 5000, "c"), fund("D", 5000, "d")],
        category_fund_map={"emas": "d", "merah": "c", "biru": "c", "hijau": "d"},
    )
    save_strategy(
        client,
        template_key=None,
        funds=[fund("E", 9000, "e"), fund("F", 1000, "f")],
        category_fund_map={"c": "f", "d": "f"},
    )
    march = funds_of(client, "2026-03")
    assert (march["e"]["carry_in"], march["f"]["carry_in"]) == (0, 900_000)
    by_name = {
        item["name"]: item["fund_key"]
        for item in client.get("/api/categories", params={"kind": "expense"}).json()
    }
    assert set(by_name.values()) == {"f"}
    # January still reads as it was recorded.
    assert _used(client, "2026-01")["emas"] == 100_000


# --- M4: a fund sent without its key ---------------------------------------------------------


def test_m4_a_fund_sent_without_key_keeps_the_key_of_its_name(client: TestClient) -> None:
    income(client, 1_000_000, "2026-10-05")
    saved = save_strategy(
        client,
        funds=[
            fund("Uang Emas", 1000),
            fund("uang merah", 5000),
            fund("Uang Biru", 2000),
            fund("Uang Hijau", 1000),
            fund("Dana Liburan", 1000),
        ],
    )
    assert [item["key"] for item in saved["funds"]] == [
        "emas",
        "merah",
        "biru",
        "hijau",
        "dana_liburan",
    ]
    november = funds_of(client, "2026-11")
    assert november["merah"]["carry_in"] == 600_000
    assert november["dana_liburan"]["carry_in"] == 0
    by_name = {
        item["name"]: item["fund_key"]
        for item in client.get("/api/categories", params={"kind": "expense"}).json()
    }
    assert by_name["Makanan & Minuman"] == "merah"
    assert by_name["Zakat"] == "emas"
