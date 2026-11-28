"""Allocation strategy: the seeded default, templates, validation, versions, reset."""

import datetime as dt
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from bububook.models import AllocationStrategy, Category
from bububook.schemas.strategies import StrategyCreate
from bububook.services.errors import InvalidInputError
from bububook.services.strategies import load_timeline, resolve_fund
from bububook.services.strategy_changes import save_strategy as save_strategy_service
from tests.ledger_fixtures import (
    THREE_COLORS,
    category_id,
    expense,
    fund,
    funds_of,
    income,
    pin_today,
    save_strategy,
    split_of,
)


@pytest.fixture(autouse=True)
def _today(client: TestClient) -> None:
    pin_today(client)


def _percents(strategy: dict[str, Any]) -> dict[str, int]:
    return {item["key"]: item["percent"] for item in strategy["funds"]}


# --- the default and the templates ------------------------------------------------------------


def test_the_seeded_default_is_3_warna_uang(client: TestClient) -> None:
    active = client.get("/api/strategies/active").json()
    assert active["template_key"] == "tiga_warna_uang"
    assert active["name"] == "3 Warna Uang"
    assert active["is_modified"] is False
    assert active["is_active"] is True
    # Emas is sorted first, and the four funds total exactly 100%.
    assert [(item["key"], item["name"], item["percent"]) for item in active["funds"]] == [
        ("emas", "Uang Emas", 1000),
        ("merah", "Uang Merah", 6000),
        ("biru", "Uang Biru", 2000),
        ("hijau", "Uang Hijau", 1000),
    ]
    assert all(item["carry_over"] for item in active["funds"])
    assert len(client.get("/api/strategies").json()) == 1


def test_only_the_first_version_is_marked_as_there_from_the_start(client: TestClient) -> None:
    """E2E round 2, C10: the seed date (January 2000) was shown as if the user chose it."""
    active = client.get("/api/strategies/active").json()
    assert (active["since_start"], active["effective_from"]) == (True, "2000-01-01")
    assert [item["since_start"] for item in client.get("/api/strategies").json()] == [True]

    saved = save_strategy(client, funds=[fund("A", 5000), fund("B", 5000)])
    assert saved["since_start"] is False
    assert client.get("/api/strategies/active").json()["since_start"] is False
    # Newest first; the stored history is as it was, the seed version keeps its date.
    listed = client.get("/api/strategies").json()
    assert [(item["since_start"], item["effective_from"]) for item in listed] == [
        (False, saved["effective_from"]),
        (True, "2000-01-01"),
    ]


def test_templates_come_from_the_prd(client: TestClient) -> None:
    templates = {item["key"]: item for item in client.get("/api/strategy-templates").json()}
    assert list(templates) == ["tiga_warna_uang", "sederhana", "kejar_tabungan", "lunasi_utang"]
    assert [key for key, item in templates.items() if item["is_default"]] == ["tiga_warna_uang"]
    assert [item["percent"] for item in templates["sederhana"]["funds"]] == [6000, 2000, 2000]
    assert [item["name"] for item in templates["sederhana"]["funds"]] == [
        "Harian dan Kewajiban",
        "Simpanan dan Investasi",
        "Dana Lain",
    ]
    assert [item["percent"] for item in templates["kejar_tabungan"]["funds"]] == [5000, 4000, 1000]
    assert [item["percent"] for item in templates["lunasi_utang"]["funds"]] == [7000, 1000, 2000]
    for template in templates.values():
        assert sum(item["percent"] for item in template["funds"]) == 10_000


# --- validation -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "percents",
    [
        [1000, 6000, 2000, 999],  # 99,99%
        [1000, 6000, 2000, 1001],  # 100,01%
        [5000, 4000],
        [10_000, 10_000],
        [0, 0],
    ],
)
def test_a_strategy_that_does_not_total_100_percent_is_refused(
    client: TestClient, percents: list[int]
) -> None:
    funds = [fund(f"Pos {number}", percent) for number, percent in enumerate(percents)]
    response = client.post("/api/strategies", json={"funds": funds})
    assert response.status_code == 422
    assert "100%" in response.json()["detail"]
    # Nothing was saved.
    assert len(client.get("/api/strategies").json()) == 1
    assert client.get("/api/strategies/active").json()["template_key"] == "tiga_warna_uang"


def test_the_number_of_funds_must_be_2_to_8(client: TestClient) -> None:
    one = client.post("/api/strategies", json={"funds": [fund("Semua", 10_000)]})
    assert one.status_code == 422
    assert "minimal 2" in one.json()["detail"]
    nine = client.post(
        "/api/strategies",
        json={"funds": [fund(f"Pos {n}", 1250 if n < 8 else 0) for n in range(9)]},
    )
    assert nine.status_code == 422
    eight = client.post(
        "/api/strategies", json={"funds": [fund(f"Pos {n}", 1250) for n in range(8)]}
    )
    assert eight.status_code == 201
    two = client.post("/api/strategies", json={"funds": [fund("A", 9999), fund("B", 1)]})
    assert two.status_code == 201


@pytest.mark.parametrize(
    "funds",
    [
        [fund("A", 5000, "sama"), fund("B", 5000, "sama")],
        [fund("Dana", 5000), fund("dana", 5000)],
        [fund("Ébène", 5000), fund("ÉBÈNE", 5000)],
        [fund("A", 5000.5), fund("B", 4999.5)],
        [fund("A", "5000"), fund("B", 5000)],
        [fund("A", -1), fund("B", 10_001)],
        [fund("A", 5000, "Kunci Salah"), fund("B", 5000)],
        [fund("", 5000), fund("B", 5000)],
    ],
)
def test_bad_funds_are_refused(client: TestClient, funds: list[dict[str, Any]]) -> None:
    assert client.post("/api/strategies", json={"funds": funds}).status_code == 422


def test_other_bad_requests(client: TestClient) -> None:
    for payload in (
        {},
        {"name": "Tanpa dana"},
        {"template_key": "tidak_ada"},
        {"template_key": "tidak_ada", "funds": THREE_COLORS},
        {"funds": THREE_COLORS, "category_fund_map": {"merah": "tidak_ada"}},
        {"funds": THREE_COLORS, "effective_from": "2026-11-02"},
        {"funds": THREE_COLORS, "effective_from": "1999-12-01"},  # before the seeded version
    ):
        response = client.post("/api/strategies", json=payload)
        assert response.status_code == 422, payload
        assert isinstance(response.json()["detail"], str | list)
    assert len(client.get("/api/strategies").json()) == 1


# --- saving --------------------------------------------------------------------------------


def test_editing_percents_marks_the_strategy_as_modified(client: TestClient) -> None:
    funds = [
        fund("Uang Emas", 1000, "emas"),
        fund("Uang Merah", 5000, "merah"),
        fund("Uang Biru", 3000, "biru"),
        fund("Uang Hijau", 1000, "hijau"),
    ]
    saved = save_strategy(client, funds=funds)
    assert saved["template_key"] == "tiga_warna_uang"
    assert saved["is_modified"] is True
    assert saved["effective_from"] == "2026-11-01"
    assert _percents(saved) == {"emas": 1000, "merah": 5000, "biru": 3000, "hijau": 1000}
    versions = client.get("/api/strategies").json()
    assert [item["is_active"] for item in versions] == [True, False]
    assert versions[1]["effective_from"] == "2000-01-01"
    # The old version is untouched.
    assert _percents(versions[1]) == {"emas": 1000, "merah": 6000, "biru": 2000, "hijau": 1000}


def test_saving_the_template_values_again_is_not_modified(client: TestClient) -> None:
    assert save_strategy(client, funds=THREE_COLORS)["is_modified"] is False
    recolored = [dict(item) for item in THREE_COLORS]
    recolored[0]["color"] = "#123456"
    recolored[1]["carry_over"] = False
    saved = save_strategy(client, funds=recolored)
    assert saved["is_modified"] is False
    assert saved["funds"][0]["color"] == "#123456"
    assert saved["funds"][1]["carry_over"] is False
    renamed = [dict(item) for item in THREE_COLORS]
    renamed[1]["name"] = "Harian"
    assert save_strategy(client, funds=renamed)["is_modified"] is True


def test_reset_restores_the_original_template(client: TestClient) -> None:
    save_strategy(
        client,
        funds=[fund("Uang Merah", 7000, "merah"), fund("Tabungan Haji", 3000)],
    )
    active = client.get("/api/strategies/active").json()
    assert active["is_modified"] is True
    assert [item["key"] for item in active["funds"]] == ["merah", "tabungan_haji"]

    response = client.post("/api/strategies/reset")
    assert response.status_code == 201
    restored = response.json()
    assert restored["template_key"] == "tiga_warna_uang"
    assert restored["name"] == "3 Warna Uang"
    assert restored["is_modified"] is False
    assert _percents(restored) == {"emas": 1000, "merah": 6000, "biru": 2000, "hijau": 1000}
    assert [item["key"] for item in restored["funds"]] == ["emas", "merah", "biru", "hijau"]
    # A new version was added; nothing was edited in place.
    assert len(client.get("/api/strategies").json()) == 3


def test_reset_of_a_custom_strategy_goes_to_3_warna_uang(client: TestClient) -> None:
    custom = save_strategy(client, template_key=None, funds=[fund("A", 5000), fund("B", 5000)])
    assert (custom["template_key"], custom["name"], custom["is_modified"]) == (None, "Bebas", False)
    edited = save_strategy(client, name="Punyaku", funds=[fund("A", 4000), fund("B", 6000)])
    assert (edited["template_key"], edited["name"]) == (None, "Punyaku")
    assert client.post("/api/strategies/reset", json={}).json()["template_key"] == (
        "tiga_warna_uang"
    )


def test_picking_a_template_uses_it_as_is(client: TestClient) -> None:
    saved = save_strategy(client, template_key="kejar_tabungan")
    assert saved["name"] == "Kejar Tabungan"
    assert saved["is_modified"] is False
    assert _percents(saved) == {"harian": 5000, "simpanan": 4000, "lain": 1000}


# --- versions --------------------------------------------------------------------------------


def test_changing_the_strategy_leaves_earlier_months_unchanged(client: TestClient) -> None:
    january = income(client, 10_000_000, "2026-01-25")
    february = income(client, 10_000_000, "2026-02-25")
    expense(client, 1_000_000, "2026-01-26")
    expense(client, 2_000_000, "2026-02-26", category="Pendidikan")
    before = {month: funds_of(client, month) for month in ("2026-01", "2026-02")}
    ledger_before = client.get("/api/allocations", params={"month": "2026-01"}).json()

    pin_today(client, dt.date(2026, 3, 10))
    saved = save_strategy(
        client,
        funds=[
            fund("Uang Emas", 500, "emas"),
            fund("Uang Merah", 5000, "merah"),
            fund("Uang Biru", 3500, "biru"),
            fund("Uang Hijau", 1000, "hijau"),
        ],
    )
    assert saved["effective_from"] == "2026-03-01"
    march = income(client, 10_000_000, "2026-03-25")

    # January and February: same split, same fund figures, same ledger.
    old_split = {"emas": 1_000_000, "merah": 6_000_000, "biru": 2_000_000, "hijau": 1_000_000}
    assert split_of(client, january["id"]) == old_split
    assert split_of(client, february["id"]) == old_split
    assert {month: funds_of(client, month) for month in ("2026-01", "2026-02")} == before
    assert client.get("/api/allocations", params={"month": "2026-01"}).json() == ledger_before
    # March uses the new version.
    assert split_of(client, march["id"]) == {
        "emas": 500_000,
        "merah": 5_000_000,
        "biru": 3_500_000,
        "hijau": 1_000_000,
    }
    summary = client.get("/api/funds/summary", params={"month": "2026-03"}).json()
    assert summary["strategy"]["id"] == saved["id"]
    old = client.get("/api/funds/summary", params={"month": "2026-02"}).json()
    assert old["strategy"]["effective_from"] == "2000-01-01"
    assert [item["planned_percent"] for item in old["funds"]] == [1000, 6000, 2000, 1000]


def test_a_new_version_applies_to_what_is_already_recorded_in_its_months(
    client: TestClient,
) -> None:
    october = income(client, 1_000_000, "2026-10-05")
    november = income(client, 1_000_000, "2026-11-05")
    custom = client.put(
        f"/api/transactions/{november['id']}/allocation",
        json={"allocations": [{"fund_key": "biru", "amount": 1_000_000}]},
    )
    assert custom.status_code == 200
    plain = income(client, 2_000_000, "2026-11-06")
    save_strategy(client, template_key="sederhana")
    # October keeps 3 Warna Uang. November is split again by the new version.
    assert set(split_of(client, october["id"])) == {"emas", "merah", "biru", "hijau"}
    assert split_of(client, plain["id"]) == {
        "harian": 1_200_000,
        "simpanan": 400_000,
        "lain": 400_000,
    }
    # The hand-made split moves to the fund that replaces Uang Biru, with the same total.
    moved = client.get(f"/api/transactions/{november['id']}/allocation").json()
    assert moved["is_override"] is True
    assert split_of(client, november["id"]) == {"harian": 0, "simpanan": 1_000_000, "lain": 0}


def test_two_saves_in_one_month_keep_only_the_newest_in_force(client: TestClient) -> None:
    save_strategy(client, template_key="sederhana")
    save_strategy(client, template_key="lunasi_utang")
    row = income(client, 1_000_000, "2026-11-20")
    assert split_of(client, row["id"]) == {"harian": 700_000, "simpanan": 100_000, "lain": 200_000}
    assert len(client.get("/api/strategies").json()) == 3
    assert [item["is_active"] for item in client.get("/api/strategies").json()].count(True) == 1


def test_a_strategy_can_replace_the_seeded_one_from_the_start(client: TestClient) -> None:
    old = income(client, 1_000_000, "2021-05-05")
    save_strategy(client, template_key="sederhana", effective_from="2000-01-01")
    assert split_of(client, old["id"]) == {"harian": 600_000, "simpanan": 200_000, "lain": 200_000}


# --- categories follow the funds --------------------------------------------------------------


def test_switching_template_moves_every_expense_category_to_a_fund_that_exists(
    client: TestClient,
) -> None:
    food = expense(client, 100_000, "2026-11-03")
    school = expense(client, 200_000, "2026-11-04", category="Pendidikan")
    alms = expense(client, 50_000, "2026-11-05", category="Zakat")
    insurance = expense(client, 70_000, "2026-11-06", category="Asuransi")
    last_month = expense(client, 10_000, "2026-10-06", category="Zakat")
    old_fund = last_month["fund_id"]

    saved = save_strategy(client, template_key="sederhana")
    keys = {item["key"] for item in saved["funds"]}
    by_id = {item["id"]: item["key"] for item in saved["funds"]}
    categories = client.get("/api/categories", params={"kind": "expense"}).json()
    assert categories
    assert all(category["fund_key"] in keys for category in categories)
    by_name = {category["name"]: category["fund_key"] for category in categories}
    assert by_name["Makanan & Minuman"] == "harian"
    assert by_name["Belanja Dapur"] == "harian"  # subcategories move with their parent
    assert by_name["Pendidikan"] == "simpanan"
    assert by_name["Dana Darurat"] == "lain"
    assert by_name["Zakat"] == "lain"

    def fund_key(row: dict[str, Any]) -> str:
        fund_id = client.get(f"/api/transactions/{row['id']}").json()["fund_id"]
        return str(by_id[fund_id])

    assert fund_key(food) == "harian"
    assert fund_key(school) == "simpanan"
    assert fund_key(alms) == "lain"
    assert fund_key(insurance) == "lain"
    # October stays in the fund of the old version.
    assert client.get(f"/api/transactions/{last_month['id']}").json()["fund_id"] == old_fund

    november = funds_of(client, "2026-11")
    assert november["harian"]["used"] == 100_000
    assert november["simpanan"]["used"] == 200_000
    assert november["lain"]["used"] == 120_000
    # A new expense lands in a fund too, and a new category can be made.
    later = expense(client, 5_000, "2026-11-07", category="Sedekah")
    assert by_id[later["fund_id"]] == "lain"
    created = client.post(
        "/api/categories", json={"name": "Hobi", "kind": "expense", "fund_key": "lain"}
    )
    assert created.status_code == 201


def test_a_mapping_says_where_the_categories_of_a_removed_fund_go(client: TestClient) -> None:
    saved = save_strategy(
        client,
        template_key=None,
        name="Dua Pos",
        funds=[fund("Hidup", 7000, "hidup"), fund("Masa Depan", 3000, "depan")],
        category_fund_map={"biru": "depan", "hijau": "depan"},
    )
    assert saved["template_key"] is None
    by_name = {
        category["name"]: category["fund_key"]
        for category in client.get("/api/categories", params={"kind": "expense"}).json()
    }
    assert by_name["Pendidikan"] == "depan"
    assert by_name["Asuransi"] == "depan"
    # No mapping and no fund with the same purpose: the fund with the largest share.
    assert by_name["Makanan & Minuman"] == "hidup"
    assert by_name["Zakat"] == "hidup"


def test_back_to_3_warna_uang_from_a_generic_template(client: TestClient) -> None:
    save_strategy(client, template_key="sederhana")
    client.post("/api/strategies/reset")
    restored = client.get("/api/strategies/active").json()
    assert restored["template_key"] == "sederhana"
    save_strategy(client, template_key="tiga_warna_uang")
    by_name = {
        category["name"]: category["fund_key"]
        for category in client.get("/api/categories", params={"kind": "expense"}).json()
    }
    assert by_name["Makanan & Minuman"] == "merah"
    assert by_name["Pendidikan"] == "biru"
    # Dana Lain held both safety and giving; it comes back as Uang Hijau.
    assert by_name["Asuransi"] == "hijau"
    assert by_name["Zakat"] == "hijau"


def test_a_parent_category_takes_its_followers_along(client: TestClient) -> None:
    food = category_id(client, "Makanan & Minuman")
    kitchen = category_id(client, "Belanja Dapur")
    snacks = category_id(client, "Jajan & Kopi")
    own = client.patch(f"/api/categories/{snacks}", json={"fund_key": "hijau"})
    assert own.status_code == 200
    spent = expense(client, 40_000, "2026-11-08", category="Belanja Dapur")
    earlier = expense(client, 40_000, "2026-11-01", category="Makanan & Minuman")
    funds = {
        item["key"]: item["id"] for item in client.get("/api/strategies/active").json()["funds"]
    }
    assert spent["fund_id"] == funds["merah"]

    assert client.patch(f"/api/categories/{food}", json={"fund_key": "biru"}).status_code == 200
    assert client.get(f"/api/categories/{kitchen}").json()["fund_key"] == "biru"
    # A subcategory that had its own Pos Dana keeps it.
    assert client.get(f"/api/categories/{snacks}").json()["fund_key"] == "hijau"
    # Expenses of the current strategy version move with the category.
    assert client.get(f"/api/transactions/{spent['id']}").json()["fund_id"] == funds["biru"]
    assert client.get(f"/api/transactions/{earlier['id']}").json()["fund_id"] == funds["biru"]
    assert funds_of(client, "2026-11")["biru"]["used"] == 80_000


# --- service level ----------------------------------------------------------------------------


def test_validation_also_holds_below_the_api(seeded: Session) -> None:
    data = StrategyCreate.model_validate(
        {"funds": [{"name": "A", "percent": 3333}, {"name": "B", "percent": 3333}]}
    )
    with pytest.raises(InvalidInputError, match="100%"):
        save_strategy_service(seeded, data, today=dt.date(2026, 11, 19))
    seeded.rollback()
    assert len(seeded.scalars(select(AllocationStrategy)).all()) == 1


def test_resolve_fund_always_finds_a_fund(seeded: Session) -> None:
    strategy = load_timeline(seeded).versions[0]
    assert resolve_fund(strategy, "biru").key == "biru"
    assert resolve_fund(strategy, "simpanan").key == "biru"
    assert resolve_fund(strategy, "harian").key == "merah"
    assert resolve_fund(strategy, "lain").key == "hijau"
    assert resolve_fund(strategy, "x", {"x": "emas"}).key == "emas"
    # Unknown key, or no key at all: the fund with the largest share.
    assert resolve_fund(strategy, "tidak_ada").key == "merah"
    assert resolve_fund(strategy, None).key == "merah"


def test_every_seeded_expense_category_maps_into_every_template(seeded: Session) -> None:
    keys = {key for key in seeded.scalars(select(Category.fund_key)).all() if key is not None}
    assert keys == {"merah", "biru", "hijau", "emas"}
    for template in ("sederhana", "kejar_tabungan", "lunasi_utang"):
        strategy = save_strategy_service(
            seeded,
            StrategyCreate(template_key=template),
            today=dt.date(2026, 11, 19),
        )
        fund_keys = {item.key for item in strategy.funds}
        used = {key for key in seeded.scalars(select(Category.fund_key)).all() if key is not None}
        assert used <= fund_keys
