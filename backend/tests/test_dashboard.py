"""Dashboard aggregation, income reminders, settings, and Tips Keuangan links."""

import datetime as dt
import json
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, insert, select

from bububook.core.settings import REPO_ROOT, Settings
from bububook.models import Category, Transaction
from bububook.models.enums import Cadence, CategoryKind, Scope, TransactionType
from bububook.services import tips
from bububook.services.ledger import sync_ledger
from bububook.services.reminders import add_months, next_occurrence
from tests.ledger_fixtures import TODAY, expense, income, pin_today, record

D = dt.date
# One dashboard read is 30 SQL statements today, whatever the number of rows. The room
# is for a new card on the page, not for a loop over rows or months.
MAX_DASHBOARD_STATEMENTS = 60
WRITES = ("INSERT", "UPDATE", "DELETE")


@pytest.fixture(autouse=True)
def _today(client: TestClient) -> None:
    pin_today(client)


def _reminder(client: TestClient, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Gaji",
        "cadence": "monthly",
        "expected_amount": 10_000_000,
        "next_due": "2026-11-25",
        **extra,
    }
    response = client.post("/api/income-reminders", json=payload)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


# --- dashboard --------------------------------------------------------------------------------


def test_an_empty_dashboard_still_answers(client: TestClient) -> None:
    response = client.get("/api/dashboard")
    assert response.status_code == 200
    body = response.json()
    assert (body["month"], body["today"]) == ("2026-11", "2026-11-19")
    assert body["totals"] == {
        "pemasukan": 0,
        "pengeluaran": 0,
        "setoran": 0,
        "sisa": 0,
        "transaction_count": 0,
        "expense_count": 0,
    }
    assert [item["key"] for item in body["funds"]["funds"]] == ["emas", "merah", "biru", "hijau"]
    assert (body["plans"], body["fund_warnings"], body["reminders"]) == ([], [], {"due": []})
    # A fresh install: Bubu is fine, nobody is blamed for an empty book.
    mood = body["mood"]
    assert (mood["mood"], mood["kenyang"], mood["disiplin"], mood["streak"]) == (
        "senang",
        100,
        100,
        0,
    )


def test_the_dashboard_sums_the_month(client: TestClient) -> None:
    income(client, 9_000_000, "2026-10-28")
    income(client, 10_000_000, "2026-11-01")
    income(client, 1_500_000, "2026-11-10")
    expense(client, 2_000_000, "2026-11-03")
    expense(client, 300_000, "2026-11-30", category="Pendidikan")
    expense(client, 999, "2026-12-01")
    record(client, "transfer", 700_000, "2026-11-05")
    plan = client.post(
        "/api/life-plans",
        json={
            "name": "Liburan",
            "target_amount": 6_000_000,
            "target_date": "2027-05-19",
            "fund_key": "biru",
        },
    ).json()
    client.post(f"/api/life-plans/{plan['id']}/contributions", json={"amount": 400_000})
    archived = client.post(
        "/api/life-plans",
        json={"name": "Lama", "target_amount": 5, "target_date": "2027-05-19", "fund_key": "biru"},
    ).json()
    client.patch(f"/api/life-plans/{archived['id']}", json={"status": "archived"})
    _reminder(client, name="Gaji", next_due="2026-11-25")
    _reminder(client, name="Proyek", kind="second_income", cadence="weekly", next_due="2026-11-19")
    _reminder(client, name="Sewa kios", cadence="yearly", next_due="2026-11-01")

    body = client.get("/api/dashboard", params={"month": "2026-11"}).json()
    assert body["totals"] == {
        "pemasukan": 11_500_000,
        "pengeluaran": 2_300_000,
        "setoran": 400_000,
        "sisa": 8_800_000,
        "transaction_count": 6,
        # C5: the income, the deposit, and the transfer are not expenses.
        "expense_count": 2,
    }
    funds = {item["key"]: item for item in body["funds"]["funds"]}
    assert funds["merah"]["carry_in"] == 5_400_000
    assert funds["merah"]["allocated"] == 6_900_000
    assert funds["merah"]["used"] == 2_000_000
    assert funds["biru"]["used"] == 700_000
    assert body["funds"]["total_allocated"] == 11_500_000
    assert [item["name"] for item in body["plans"]] == ["Liburan"]
    assert body["plans"][0]["saved_amount"] == 400_000
    assert body["plans"][0]["required_monthly"] == 933_334
    # Due today and overdue reminders, oldest first; the one for next week is not shown.
    assert [
        (item["name"], item["state"], item["days_overdue"]) for item in body["reminders"]["due"]
    ] == [
        ("Sewa kios", "overdue", 18),
        ("Proyek", "due", 0),
    ]
    assert body["reminders"]["due"][1]["kind"] == "second_income"

    october = client.get("/api/dashboard", params={"month": "2026-10"}).json()
    assert october["totals"]["pemasukan"] == 9_000_000
    assert october["totals"]["transaction_count"] == 1
    assert client.get("/api/dashboard", params={"month": "2026-1"}).status_code == 422


def test_dashboard_stays_fast_with_50000_transactions(client: TestClient) -> None:
    """PRD: the dashboard loads in under 1 second with 50.000 transactions."""
    total = 50_000
    with client.app.state.session_factory() as session:  # type: ignore[attr-defined]
        categories = session.scalars(
            select(Category.id).where(Category.kind == CategoryKind.EXPENSE)
        ).all()
        now = dt.datetime(2026, 11, 19, tzinfo=dt.UTC)
        rows: list[dict[str, Any]] = []
        for number in range(total):
            day = D(2023, 1, 1) + dt.timedelta(days=number % 1400)  # up to October 2026
            is_income = number % 25 == 0
            rows.append(
                {
                    "date": day,
                    "type": TransactionType.PEMASUKAN if is_income else TransactionType.PENGELUARAN,
                    "amount": 7_500_000 + number if is_income else -(10_000 + number % 90_000),
                    "description": f"baris {number}",
                    "category_id": None if is_income else categories[number % len(categories)],
                    "scope": Scope.PRIBADI,
                    "scope_set_by_user": False,
                    "is_emergency": number % 97 == 0,
                    "dedup_hash": f"perf-{number:064d}"[-64:],
                    "created_at": now,
                    "updated_at": now,
                }
            )
        for start in range(0, total, 5000):
            session.execute(insert(Transaction), rows[start : start + 5000])
        session.commit()
        result = sync_ledger(session)
        assert result.incomes_allocated == total // 25
        assert result.expenses_stamped == total - total // 25

    # How much work one read is, counted and not timed (P4-L4, P5-L4): the number of
    # SQL statements does not depend on how busy the machine is. A loop over rows or
    # over months would show up here as hundreds of statements.
    statements: list[str] = []

    def count(conn: Any, cursor: Any, statement: str, *args: Any) -> None:
        statements.append(statement)

    engine = client.app.state.engine  # type: ignore[attr-defined]
    client.get("/api/dashboard", params={"month": "2026-10"})  # the first read saves the snapshot
    event.listen(engine, "before_cursor_execute", count)
    try:
        assert client.get("/api/dashboard", params={"month": "2026-10"}).status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert 0 < len(statements) <= MAX_DASHBOARD_STATEMENTS, len(statements)
    # A read of a month that was already looked at changes nothing.
    assert not [text for text in statements if text.lstrip().upper().startswith(WRITES)]

    timings: list[float] = []
    body: dict[str, Any] = {}
    for _ in range(3):
        started = time.perf_counter()
        response = client.get("/api/dashboard", params={"month": "2026-10"})
        timings.append(time.perf_counter() - started)
        assert response.status_code == 200
        body = response.json()
    # The best of three runs must meet the PRD target; a normal run takes a small
    # fraction of it, so this only fails when the aggregation stops scaling. It is the
    # loose bound: the statement count above is the check that cannot flake.
    assert min(timings) < 1.0, timings

    # The figures are the real sums, not an estimate.
    october = [row for row in rows if D(2026, 10, 1) <= row["date"] < D(2026, 11, 1)]
    incomes = sum(row["amount"] for row in october if row["amount"] > 0)
    spent = -sum(row["amount"] for row in october if row["amount"] < 0)
    assert body["totals"]["pemasukan"] == incomes
    assert body["totals"]["pengeluaran"] == spent
    assert body["totals"]["transaction_count"] == len(october)
    assert body["funds"]["total_allocated"] == incomes
    assert body["funds"]["total_used"] == spent
    # Carry over covers every earlier month: income minus spending before October.
    earlier = sum(row["amount"] for row in rows if row["date"] < D(2026, 10, 1))
    assert sum(item["carry_in"] for item in body["funds"]["funds"]) == earlier
    assert sum(item["remaining"] for item in body["funds"]["funds"]) == earlier + incomes - spent


# --- income reminders -------------------------------------------------------------------------


def test_reminder_dates() -> None:
    assert add_months(D(2026, 1, 31), 1) == D(2026, 2, 28)
    assert add_months(D(2028, 1, 31), 1) == D(2028, 2, 29)
    assert add_months(D(2026, 12, 15), 1) == D(2027, 1, 15)
    assert add_months(D(2028, 2, 29), 12) == D(2029, 2, 28)
    assert next_occurrence(D(2026, 11, 19), Cadence.DAILY) == D(2026, 11, 20)
    assert next_occurrence(D(2026, 11, 19), Cadence.WEEKLY) == D(2026, 11, 26)
    assert next_occurrence(D(2026, 11, 19), Cadence.MONTHLY) == D(2026, 12, 19)
    assert next_occurrence(D(2026, 11, 19), Cadence.YEARLY) == D(2027, 11, 19)


def test_reminders_crud(client: TestClient) -> None:
    salary = _reminder(client)
    assert (salary["kind"], salary["state"], salary["days_overdue"]) == ("main", "upcoming", 0)
    side = _reminder(
        client, name="Jualan", kind="second_income", cadence="daily", next_due="2026-11-10"
    )
    assert (side["state"], side["days_overdue"]) == ("overdue", 9)
    assert [item["name"] for item in client.get("/api/income-reminders").json()] == [
        "Jualan",
        "Gaji",
    ]

    edited = client.patch(
        f"/api/income-reminders/{salary['id']}",
        json={"expected_amount": 12_000_000, "next_due": "2026-11-19"},
    ).json()
    assert (edited["expected_amount"], edited["state"]) == (12_000_000, "due")

    # The income came in: the reminder moves on, never to a day that has passed.
    received = client.post(f"/api/income-reminders/{salary['id']}/received").json()
    assert (received["next_due"], received["state"]) == ("2026-12-19", "upcoming")
    caught_up = client.post(f"/api/income-reminders/{side['id']}/received").json()
    assert (caught_up["next_due"], caught_up["state"]) == ("2026-11-19", "due")

    assert client.delete(f"/api/income-reminders/{side['id']}").status_code == 204
    assert client.delete(f"/api/income-reminders/{side['id']}").status_code == 404
    assert client.patch("/api/income-reminders/999", json={"name": "x"}).status_code == 404
    assert client.post("/api/income-reminders/999/received").status_code == 404
    for payload in (
        {"name": "x", "cadence": "hourly", "expected_amount": 1, "next_due": "2026-11-25"},
        {"name": "x", "cadence": "daily", "expected_amount": -1, "next_due": "2026-11-25"},
        {"name": "x", "cadence": "daily", "expected_amount": 1.5, "next_due": "2026-11-25"},
        {"name": "", "cadence": "daily", "expected_amount": 1, "next_due": "2026-11-25"},
        {"name": "x", "cadence": "daily", "expected_amount": 1},
    ):
        assert client.post("/api/income-reminders", json=payload).status_code == 422, payload
    assert (
        client.patch(f"/api/income-reminders/{salary['id']}", json={"cadence": None}).status_code
        == 422
    )


# --- settings --------------------------------------------------------------------------------


def test_settings_defaults_and_updates(client: TestClient, settings: Settings) -> None:
    body = client.get("/api/settings").json()
    assert body["mood"] == {
        "sedih_days": 3,
        "marah_days": 7,
        "disiplin_sedih": 60,
        "disiplin_marah": 40,
    }
    assert body["mascot_pack"] == "bubu"
    assert body["ai"] == {"provider": "none", "model": "", "enabled": False}
    assert body["data_dir"] == str(settings.data_dir)
    assert body["statements_dir"] == str(settings.statements_dir)
    assert set(body) == {"mood", "mascot_pack", "ai", "data_dir", "statements_dir", "port"}
    assert set(body["ai"]) == {"provider", "model", "enabled"}

    changed = client.put("/api/settings", json={"mood": {"sedih_days": 2, "marah_days": 5}})
    assert changed.status_code == 200
    assert changed.json()["mood"]["sedih_days"] == 2
    # A pack that is not installed cannot be chosen (see test_mascots.py).
    assert client.put("/api/settings", json={"mascot_pack": "kucing-oren"}).status_code == 422
    again = client.put("/api/settings", json={"mascot_pack": "bubu"}).json()
    assert again["mascot_pack"] == "bubu"
    stored = client.get("/api/settings").json()
    assert stored["mood"] == {
        "sedih_days": 2,
        "marah_days": 5,
        "disiplin_sedih": 60,
        "disiplin_marah": 40,
    }
    for payload in (
        {"mood": {"sedih_days": 5}},  # not below marah_days
        {"mood": {"marah_days": 2}},
        {"mood": {"sedih_days": 0}},
        {"mood": {"disiplin_marah": 60}},
        {"mood": {"disiplin_sedih": 101}},
        {"mood": {"sedih_days": 2.5}},
        {"mascot_pack": "../rahasia"},
        {"ai": {"provider": "anthropic"}},
        {"seed.strategy": "0"},
    ):
        assert client.put("/api/settings", json=payload).status_code == 422, payload
    assert client.get("/api/settings").json() == stored


# --- tips --------------------------------------------------------------------------------


def _write_links(settings: Settings, entries: Any) -> None:
    settings.content_dir.mkdir(parents=True, exist_ok=True)
    (settings.content_dir / "links.json").write_text(json.dumps(entries), encoding="utf-8")


def test_tips_links_hide_entries_without_a_url(client: TestClient, settings: Settings) -> None:
    # No file at all: an empty list, not an error.
    assert client.get("/api/tips/links").json() == []
    _write_links(
        settings,
        [
            {"platform": "instagram", "label": "Kanal A", "description": "Instagram", "url": ""},
            {"platform": "tiktok", "label": "Kanal B", "description": "TikTok", "url": "   "},
            {
                "platform": "youtube",
                "label": "Kanal C",
                "description": "YouTube",
                "url": "https://video.example/kanal-c",
            },
            {"platform": "youtube", "label": "Tanpa url"},
            {"platform": "blog", "label": "Lain", "url": "https://blog.example/"},
            {"platform": "instagram", "label": "Skema", "url": "javascript:alert(1)"},
            {"platform": "instagram", "label": "Http", "url": "http://foto.example/x"},
            {"platform": "instagram", "label": "Angka", "url": 5},
            "bukan objek",
        ],
    )
    response = client.get("/api/tips/links")
    assert response.status_code == 200
    assert response.json() == [
        {
            "platform": "youtube",
            "label": "Kanal C",
            "description": "YouTube",
            "url": "https://video.example/kanal-c",
        }
    ]


def test_tips_links_survive_a_broken_file(client: TestClient, settings: Settings) -> None:
    settings.content_dir.mkdir(parents=True, exist_ok=True)
    (settings.content_dir / "links.json").write_text("{ bukan json", encoding="utf-8")
    assert client.get("/api/tips/links").json() == []
    _write_links(settings, {"platform": "youtube"})
    assert client.get("/api/tips/links").json() == []


def test_the_shipped_links_file_has_no_url_so_every_card_is_hidden() -> None:
    path = REPO_ROOT / "content" / "links.json"
    entries = json.loads(path.read_text(encoding="utf-8"))
    assert [entry["platform"] for entry in entries] == ["instagram", "tiktok", "youtube"]
    assert all(entry["url"] == "" for entry in entries)
    assert tips.load_links(REPO_ROOT / "content") == []


def test_reading_the_links_opens_no_connection(tmp_path: Path) -> None:
    # conftest refuses every connection that leaves this machine, so a call to a
    # platform would fail this test.
    (tmp_path / "links.json").write_text(
        json.dumps([{"platform": "tiktok", "label": "K", "url": "https://klip.example/k"}]),
        encoding="utf-8",
    )
    links = tips.load_links(tmp_path)
    assert [(link.platform, link.url, link.description) for link in links] == [
        ("tiktok", "https://klip.example/k", "")
    ]


def test_today_is_the_real_day_by_default() -> None:
    from bububook.api.deps import get_today

    assert abs((get_today() - dt.date.today()).days) <= 1
    assert D(2026, 11, 19) == TODAY
