"""Pos Dana month view with carry over, the allocation ledger, and its CSV export."""

import csv
import datetime as dt
import io

import pytest
from fastapi.testclient import TestClient

from tests.ledger_fixtures import (
    THREE_COLORS,
    expense,
    fund,
    funds_of,
    income,
    pin_today,
    record,
    save_strategy,
)


@pytest.fixture(autouse=True)
def _today(client: TestClient) -> None:
    pin_today(client)


def test_month_view_shows_allocated_used_remaining_and_percent_used(client: TestClient) -> None:
    income(client, 10_000_000, "2026-11-01")
    expense(client, 1_500_000, "2026-11-03")
    expense(client, 500_000, "2026-11-04", category="Listrik", is_emergency=True)
    expense(client, 250_000, "2026-11-05", category="Zakat")
    record(client, "setoran", 1_000_000, "2026-11-06", fund_key="biru")

    response = client.get("/api/funds/summary", params={"month": "2026-11"})
    assert response.status_code == 200
    body = response.json()
    assert body["month"] == "2026-11"
    assert body["strategy"]["template_key"] == "tiga_warna_uang"
    assert (body["total_allocated"], body["total_used"]) == (10_000_000, 3_250_000)
    assert [item["key"] for item in body["funds"]] == ["emas", "merah", "biru", "hijau"]
    funds = {item["key"]: item for item in body["funds"]}

    merah = funds["merah"]
    assert (merah["allocated"], merah["used"], merah["remaining"]) == (
        6_000_000,
        2_000_000,
        4_000_000,
    )
    assert merah["used_emergency"] == 500_000
    assert merah["carry_in"] == 0
    assert merah["percent_used"] == 3333
    assert merah["planned_percent"] == 6000
    assert merah["actual_percent"] == 6154  # 2.000.000 of 3.250.000 spent, rounded (C8)
    assert merah["is_negative"] is False
    assert (funds["emas"]["used"], funds["emas"]["percent_used"]) == (250_000, 2500)
    assert (funds["biru"]["used"], funds["biru"]["remaining"]) == (1_000_000, 1_000_000)
    assert (funds["hijau"]["used"], funds["hijau"]["percent_used"]) == (0, 0)
    assert funds["hijau"]["actual_percent"] == 0
    # Every figure is a whole number of rupiah or basis points.
    for item in funds.values():
        for name in ("carry_in", "allocated", "used", "remaining", "percent_used"):
            assert isinstance(item[name], int)


def test_unused_balance_carries_over_to_the_next_month(client: TestClient) -> None:
    income(client, 10_000_000, "2026-09-01")
    expense(client, 4_000_000, "2026-09-10")
    income(client, 10_000_000, "2026-10-01")
    expense(client, 7_500_000, "2026-10-10")
    expense(client, 100_000, "2026-11-02")

    september = funds_of(client, "2026-09")["merah"]
    assert (september["carry_in"], september["remaining"]) == (0, 2_000_000)
    october = funds_of(client, "2026-10")["merah"]
    assert (october["carry_in"], october["allocated"], october["used"]) == (
        2_000_000,
        6_000_000,
        7_500_000,
    )
    assert october["remaining"] == 500_000
    assert october["percent_used"] == 9375  # 7.500.000 of 8.000.000 available
    november = funds_of(client, "2026-11")
    assert (november["merah"]["carry_in"], november["merah"]["remaining"]) == (500_000, 400_000)
    assert november["merah"]["percent_used"] == 2000
    # Funds nobody touched carry everything they received.
    assert november["biru"]["carry_in"] == 4_000_000
    assert november["emas"]["remaining"] == 2_000_000
    # A month before any record is empty.
    assert all(item["carry_in"] == 0 for item in funds_of(client, "2026-08").values())


def test_a_fund_may_go_negative_and_the_debt_carries_over(client: TestClient) -> None:
    income(client, 1_000_000, "2026-10-01")
    expense(client, 900_000, "2026-10-05")
    october = funds_of(client, "2026-10")["merah"]
    assert (october["remaining"], october["is_negative"]) == (-300_000, True)
    assert october["percent_used"] == 15_000
    november = funds_of(client, "2026-11")["merah"]
    assert (november["carry_in"], november["remaining"], november["is_negative"]) == (
        -300_000,
        -300_000,
        True,
    )
    assert november["percent_used"] == 0
    expense(client, 50_000, "2026-11-05")
    # Spending with nothing available has no percentage.
    assert funds_of(client, "2026-11")["merah"]["percent_used"] is None


def test_a_fund_that_resets_monthly_does_not_carry_over(client: TestClient) -> None:
    funds = [dict(item) for item in THREE_COLORS]
    funds[1]["carry_over"] = False  # Uang Merah resets monthly
    save_strategy(client, funds=funds, effective_from="2000-01-01")
    income(client, 10_000_000, "2026-09-01")
    expense(client, 1_000_000, "2026-09-10")
    income(client, 10_000_000, "2026-10-01")

    october = funds_of(client, "2026-10")
    assert (october["merah"]["carry_in"], october["merah"]["remaining"]) == (0, 6_000_000)
    assert october["merah"]["carry_over"] is False
    assert october["biru"]["carry_in"] == 2_000_000
    assert funds_of(client, "2026-11")["merah"]["carry_in"] == 0

    # Switched back to carry over from November: only the last reset month comes along.
    pin_today(client, dt.date(2026, 11, 19))
    save_strategy(client, funds=THREE_COLORS)
    expense(client, 500_000, "2026-10-20")
    november = funds_of(client, "2026-11")["merah"]
    assert november["carry_in"] == 5_500_000  # October only: 6.000.000 - 500.000
    assert funds_of(client, "2026-11")["biru"]["carry_in"] == 4_000_000


def test_balances_follow_the_funds_across_a_template_switch(client: TestClient) -> None:
    income(client, 10_000_000, "2026-10-01")
    expense(client, 1_000_000, "2026-10-10")
    save_strategy(client, template_key="sederhana")  # from 2026-11-01
    income(client, 5_000_000, "2026-11-01")

    october = funds_of(client, "2026-10")
    assert set(october) == {"emas", "merah", "biru", "hijau"}
    assert october["merah"]["remaining"] == 5_000_000
    november = funds_of(client, "2026-11")
    assert set(november) == {"harian", "simpanan", "lain"}
    assert november["harian"]["carry_in"] == 5_000_000
    assert november["simpanan"]["carry_in"] == 2_000_000
    # Uang Hijau and Uang Emas both continue in Dana Lain.
    assert november["lain"]["carry_in"] == 2_000_000
    assert november["harian"]["allocated"] == 3_000_000
    # Nothing is lost on the way.
    assert sum(item["remaining"] for item in november.values()) == 14_000_000


def test_a_removed_fund_hands_its_balance_to_the_mapped_fund(client: TestClient) -> None:
    income(client, 10_000_000, "2026-10-01")
    save_strategy(
        client,
        template_key=None,
        funds=[fund("Hidup", 6000, "merah"), fund("Tabungan", 4000, "tabungan")],
        category_fund_map={"biru": "tabungan", "hijau": "tabungan", "emas": "tabungan"},
    )
    november = funds_of(client, "2026-11")
    assert november["merah"]["carry_in"] == 6_000_000
    assert november["tabungan"]["carry_in"] == 4_000_000


def test_month_must_be_well_formed(client: TestClient) -> None:
    for month in ("2026-13", "2026-1", "202611", "abcd-ef"):
        assert client.get("/api/funds/summary", params={"month": month}).status_code == 422
        assert client.get("/api/allocations", params={"month": month}).status_code == 422
    # Without a month: the current one.
    assert client.get("/api/funds/summary").json()["month"] == "2026-11"
    assert client.get("/api/allocations").json()["month"] == "2026-11"


# --- ledger --------------------------------------------------------------------------------


def test_the_ledger_lists_each_income_with_its_split_and_each_fund_balance(
    client: TestClient,
) -> None:
    income(client, 1_000_000, "2026-10-28", description="Bulan lalu")
    salary = income(client, 10_000_000, "2026-11-01", description="Gaji")
    bonus = income(client, 999, "2026-11-15", description="Bonus")
    client.put(
        f"/api/transactions/{bonus['id']}/allocation",
        json={"allocations": [{"fund_key": "biru", "amount": 999}]},
    )
    expense(client, 600_000, "2026-11-16")

    body = client.get("/api/allocations", params={"month": "2026-11"}).json()
    assert body["strategy"]["name"] == "3 Warna Uang"
    assert [item["transaction_id"] for item in body["incomes"]] == [salary["id"], bonus["id"]]
    first, second = body["incomes"]
    assert (first["amount"], first["is_override"]) == (10_000_000, False)
    assert [(share["fund_key"], share["amount"]) for share in first["allocations"]] == [
        ("emas", 1_000_000),
        ("merah", 6_000_000),
        ("biru", 2_000_000),
        ("hijau", 1_000_000),
    ]
    assert second["is_override"] is True
    assert sum(share["amount"] for share in second["allocations"]) == 999
    funds = {item["key"]: item for item in body["funds"]}
    # Opening balance from October, closing balance after November.
    assert (funds["merah"]["carry_in"], funds["merah"]["remaining"]) == (600_000, 6_000_000)
    assert funds["biru"]["allocated"] == 2_000_999


def test_the_ledger_can_be_exported_as_csv(client: TestClient) -> None:
    income(client, 1_000_000, "2026-10-28", description="Bulan lalu")
    income(client, 10_000_000, "2026-11-01", description="Gaji, November")
    income(client, 500, "2026-11-02", description="=SUM(A1:A9)")
    expense(client, 600_000, "2026-11-16")

    response = client.get("/api/allocations/export", params={"month": "2026-11"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert 'filename="bububook-alokasi-2026-11.csv"' in response.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert rows[0] == [
        "tanggal",
        "deskripsi",
        "pemasukan",
        "kode_pos_dana",
        "pos_dana",
        "alokasi",
        "diubah_manual",
    ]
    # Two parts with an empty line between them: the splits, then the balances.
    gap = rows.index([])
    rows, balances = rows[:gap], rows[gap + 1 :]
    assert len(rows) == 1 + 2 * 4
    assert rows[1] == [
        "2026-11-01",
        "Gaji, November",
        "10000000",
        "emas",
        "Uang Emas",
        "1000000",
        "tidak",
    ]
    assert sum(int(row[5]) for row in rows[1:5]) == 10_000_000
    # A description that looks like a formula is neutralized.
    assert rows[5][1] == "'=SUM(A1:A9)"

    everything = client.get("/api/allocations/export")
    assert 'filename="bububook-alokasi.csv"' in everything.headers["content-disposition"]
    all_rows = list(csv.reader(io.StringIO(everything.content.decode("utf-8-sig"))))
    all_balances = all_rows[all_rows.index([]) + 1 :]
    all_rows = all_rows[: all_rows.index([])]
    assert len(all_rows) == 1 + 3 * 4
    assert all_rows[1][0] == "2026-10-28"

    # P4-L3: the running balance of each Pos Dana (PRD F3), as on the ledger page.
    assert balances[0] == [
        "bulan",
        "kode_pos_dana",
        "pos_dana",
        "saldo_awal",
        "alokasi",
        "terpakai",
        "saldo_akhir",
    ]
    page = client.get("/api/funds/summary", params={"month": "2026-11"}).json()["funds"]
    assert [row[1] for row in balances[1:]] == [shown["key"] for shown in page]
    for row, shown in zip(balances[1:], page, strict=True):
        assert row == [
            "2026-11",
            shown["key"],
            shown["name"],
            str(shown["carry_in"]),
            str(shown["allocated"]),
            str(shown["used"]),
            str(shown["remaining"]),
        ]
        assert int(row[3]) + int(row[4]) - int(row[5]) == int(row[6])
    merah = next(row for row in balances[1:] if row[1] == "merah")
    assert merah[3:] == ["600000", "6000300", "600000", "6000300"]
    # Every month: October and November, oldest first, each with its own opening balance.
    assert [row[0] for row in all_balances[1:]] == ["2026-10"] * 4 + ["2026-11"] * 4
    october = next(row for row in all_balances[1:] if row[:2] == ["2026-10", "merah"])
    assert october[3:] == ["0", "600000", "0", "600000"]
    assert all_balances[5:] == balances[1:]


def test_the_export_of_an_empty_ledger_has_both_headers_and_no_rows(client: TestClient) -> None:
    rows = list(
        csv.reader(io.StringIO(client.get("/api/allocations/export").content.decode("utf-8-sig")))
    )
    assert [row[0] for row in rows if row] == ["tanggal", "bulan"]
    one_month = client.get("/api/allocations/export", params={"month": "2026-11"})
    month_rows = list(csv.reader(io.StringIO(one_month.content.decode("utf-8-sig"))))
    assert [row[0] for row in month_rows if row] == ["tanggal", "bulan"] + ["2026-11"] * 4
    assert client.get("/api/allocations/export", params={"month": "bukan"}).status_code == 422
