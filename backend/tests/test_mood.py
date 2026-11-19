"""Bubu's mood engine: Kenyang, Disiplin, streak, check-ins, reasons, milestones.

Every test pins "today"; nothing here depends on the real date.
"""

import datetime as dt
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session

from bububook.models import DailyCheckin, LifePlan, MoodSnapshot
from bububook.models.enums import Mood
from bububook.services import mood as mood_service
from tests.import_fixtures import SIMPLE_CSV
from tests.ledger_fixtures import TODAY, expense, income, pin_today

D = dt.date


@pytest.fixture
def client(client: TestClient) -> TestClient:
    """The shared client with "today" pinned. Pure-rule tests do not start an app."""
    pin_today(client)
    return client


def _day(client: TestClient, offset: int) -> dt.date:
    """Move the pinned date to `offset` days after TODAY."""
    day = TODAY + dt.timedelta(days=offset)
    pin_today(client, day)
    return day


def _mood(client: TestClient) -> dict[str, Any]:
    response = client.get("/api/mood")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _codes(mood: dict[str, Any]) -> list[str]:
    return [reason["code"] for reason in mood["reasons"]]


def _feed(client: TestClient, day: dt.date | None = None) -> None:
    """One small record. With no income yet it cannot touch Disiplin."""
    expense(client, 10_000, (day or TODAY).isoformat())


def _plan(client: TestClient, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Dana Darurat",
        "target_amount": 1_000_000,
        "target_date": "2028-11-19",
        "fund_key": "hijau",
        **extra,
    }
    response = client.post("/api/life-plans", json=payload)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def _created_on(client: TestClient, plan_id: int, day: dt.date) -> None:
    with client.app.state.session_factory() as session:  # type: ignore[attr-defined]
        plan = session.get(LifePlan, plan_id)
        # Noon UTC: the same calendar day wherever the tests run.
        plan.created_at = dt.datetime(day.year, day.month, day.day, 12, tzinfo=dt.UTC)
        session.commit()


def _contribute(client: TestClient, plan_id: int, amount: int) -> None:
    response = client.post(f"/api/life-plans/{plan_id}/contributions", json={"amount": amount})
    assert response.status_code == 201, response.text


def _count(client: TestClient, model: Any) -> int:
    with client.app.state.session_factory() as session:  # type: ignore[attr-defined]
        return int(session.scalar(select(func.count()).select_from(model)) or 0)


# --- pure rules ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("days", "expected"),
    [(0, 100), (1, 86), (2, 72), (3, 58), (6, 15), (7, 0), (30, 0)],
)
def test_kenyang_drops_evenly_and_is_empty_on_the_marah_day(days: int, expected: int) -> None:
    assert mood_service.kenyang_for(days, 7) == expected


@pytest.mark.parametrize(
    ("over", "budget", "expected"),
    [
        (0, 600_000, 0),
        (1, 600_000, 1),  # any overspend costs at least a point
        (60_000, 600_000, 10),  # 10 percent over: 10 points
        (600_000, 600_000, 45),  # capped
        (5_000, 0, 45),  # nothing to measure against: the cap
    ],
)
def test_fund_penalty_is_proportional_and_capped(over: int, budget: int, expected: int) -> None:
    assert mood_service.fund_penalty(over, budget) == expected


# --- Kenyang and the three moods ----------------------------------------------------------


def test_a_fresh_install_is_not_blamed(client: TestClient) -> None:
    mood = _mood(client)
    assert (mood["mood"], mood["kenyang"], mood["disiplin"], mood["streak"]) == (
        "senang",
        100,
        100,
        0,
    )
    assert mood["date"] == TODAY.isoformat()
    assert mood["recorded_today"] is False
    assert mood["checkin"] is None
    assert _codes(mood) == ["new_bowl"]
    # The empty bowl still gets hungry: the count starts on the first day of use.
    _day(client, 3)
    assert (_mood(client)["mood"], _codes(_mood(client))) == ("sedih", ["never_recorded"])
    _day(client, 7)
    assert _mood(client)["mood"] == "marah"


def test_days_without_a_record_walk_through_the_moods(client: TestClient) -> None:
    _feed(client)
    today = _mood(client)
    assert (today["mood"], today["kenyang"], today["days_without_record"]) == ("senang", 100, 0)
    assert today["recorded_today"] is True
    assert today["checkin"] == "recorded"
    assert "recorded_today" in _codes(today)

    expected = {1: "senang", 2: "senang", 3: "sedih", 6: "sedih", 7: "marah", 40: "marah"}
    for offset, name in expected.items():
        _day(client, offset)
        mood = _mood(client)
        assert (mood["mood"], mood["days_without_record"]) == (name, offset), offset
        assert mood["recorded_today"] is False
    # Bubu never dies: the meter stops at zero and nothing else changes.
    assert (mood["kenyang"], mood["disiplin"]) == (0, 100)


def test_seven_days_without_a_record_is_marah_and_one_record_lifts_it(
    client: TestClient,
) -> None:
    """The acceptance check of the phase (PRD F6)."""
    _feed(client)
    day = _day(client, 7)
    mood = _mood(client)
    assert (mood["mood"], mood["kenyang"], mood["expression"]) == ("marah", 0, "marah")
    assert _codes(mood)[0] == "no_record_long"
    assert "7 hari" in mood["reasons"][0]["text"]
    assert client.get("/api/dashboard").json()["mood"]["mood"] == "marah"

    _feed(client, day)
    # The very next read, on the mood endpoint and on the dashboard.
    lifted = _mood(client)
    assert (lifted["mood"], lifted["kenyang"], lifted["streak"]) == ("senang", 100, 1)
    assert client.get("/api/dashboard").json()["mood"]["mood"] == "senang"


def test_a_longer_gap_recovers_with_one_record_too(client: TestClient) -> None:
    _feed(client)
    _day(client, 200)
    assert _mood(client)["mood"] == "marah"
    # A check-in is enough: no transaction is needed.
    assert client.post("/api/checkins").json()["mood"]["mood"] == "senang"


def test_thresholds_come_from_the_settings(client: TestClient) -> None:
    _feed(client)
    changed = client.put("/api/settings", json={"mood": {"sedih_days": 1, "marah_days": 2}})
    assert changed.status_code == 200
    _day(client, 1)
    assert _mood(client)["mood"] == "sedih"
    _day(client, 2)
    mood = _mood(client)
    assert (mood["mood"], mood["kenyang"]) == ("marah", 0)


# --- what counts as a record --------------------------------------------------------------


def test_a_back_dated_record_feeds_today_and_fills_no_past_day(client: TestClient) -> None:
    _feed(client)
    day = _day(client, 10)
    # Recorded today, dated last week: today counts, the days in between do not.
    _feed(client, day - dt.timedelta(days=5))
    mood = _mood(client)
    assert (mood["mood"], mood["recorded_today"], mood["streak"]) == ("senang", True, 1)
    with client.app.state.session_factory() as session:  # type: ignore[attr-defined]
        days = sorted(session.scalars(select(DailyCheckin.date)))
    assert days == [TODAY, day]


def test_an_import_of_old_rows_feeds_bubu_today(client: TestClient) -> None:
    _feed(client)
    day = _day(client, 8)
    assert _mood(client)["mood"] == "marah"
    first = client.post("/api/imports", files={"file": ("mutasi.csv", SIMPLE_CSV.encode())})
    assert first.status_code == 201, first.text
    assert first.json()["row_count"] > 0
    mood = _mood(client)
    assert (mood["mood"], mood["recorded_today"], mood["streak"]) == ("senang", True, 1)

    # The same file on a later day brings nothing new, so it is not a record.
    later = _day(client, 9)
    again = client.post("/api/imports", files={"file": ("mutasi.csv", SIMPLE_CSV.encode())})
    assert again.json()["duplicate"] is True
    assert _mood(client)["recorded_today"] is False
    with client.app.state.session_factory() as session:  # type: ignore[attr-defined]
        days = sorted(session.scalars(select(DailyCheckin.date)))
    assert days == [TODAY, day]
    assert later not in days


def test_editing_a_transaction_is_not_a_record(client: TestClient) -> None:
    created = expense(client, 10_000, TODAY.isoformat())
    _day(client, 4)
    patched = client.patch(f"/api/transactions/{created['id']}", json={"scope": "keluarga"})
    assert patched.status_code == 200, patched.text
    assert _mood(client)["recorded_today"] is False


# --- streak and check-ins -----------------------------------------------------------------


def test_streak_counts_consecutive_days_and_resets_after_a_missed_day(
    client: TestClient,
) -> None:
    _feed(client)
    assert _mood(client)["streak"] == 1
    _day(client, 1)
    checked = client.post("/api/checkins", json={"kind": "no_transaction_today"})
    assert checked.status_code == 200, checked.text
    assert checked.json()["checkin"]["kind"] == "no_transaction_today"
    assert checked.json()["mood"]["streak"] == 2
    day = _day(client, 2)
    _feed(client, day)
    mood = _mood(client)
    assert mood["streak"] == 3
    assert "streak" in [reason["code"] for reason in mood["reasons"]]

    # Day 3, nothing recorded yet: yesterday's streak stays visible until the day ends.
    _day(client, 3)
    waiting = _mood(client)
    assert (waiting["streak"], waiting["recorded_today"]) == (3, False)
    # Day 4: day 3 passed without a record, so the streak is gone.
    day = _day(client, 4)
    assert _mood(client)["streak"] == 0
    _feed(client, day)
    assert _mood(client)["streak"] == 1


def test_checkin_is_for_today_only_and_never_downgrades_a_record(client: TestClient) -> None:
    first = client.post("/api/checkins")
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["checkin"] == {"date": TODAY.isoformat(), "kind": "no_transaction_today"}
    assert body["mood"]["kenyang"] == 100
    assert body["mood"]["recorded_today"] is True
    assert "checked_in_today" in _codes(body["mood"])
    # Twice changes nothing.
    assert client.post("/api/checkins").json()["checkin"] == body["checkin"]
    assert _count(client, DailyCheckin) == 1

    _feed(client)
    assert _mood(client)["checkin"] == "recorded"
    again = client.post("/api/checkins", json={"kind": "no_transaction_today"})
    assert again.json()["checkin"]["kind"] == "recorded"
    assert _count(client, DailyCheckin) == 1

    for payload in ({"kind": "besok"}, {"date": "2026-01-01"}, {"kind": None}):
        assert client.post("/api/checkins", json=payload).status_code == 422, payload


# --- Disiplin -----------------------------------------------------------------------------


def test_overspending_a_pos_dana_lowers_disiplin_in_proportion(client: TestClient) -> None:
    income(client, 1_000_000, "2026-11-02")  # Uang Merah receives Rp600.000
    expense(client, 600_000, "2026-11-03")
    within = _mood(client)
    assert (within["disiplin"], within["mood"]) == (100, "senang")
    assert "funds_within" in _codes(within)

    expense(client, 60_000, "2026-11-04")  # 10 percent over
    over = _mood(client)
    assert (over["disiplin"], over["mood"], over["expression"]) == (90, "senang", "waspada")
    reason = next(item for item in over["reasons"] if item["code"] == "fund_over")
    assert "Uang Merah" in reason["text"]
    assert "Rp60.000" in reason["text"]
    assert reason["tone"] == "warning"

    expense(client, 2_000_000, "2026-11-05")  # far over: capped at 45 points
    far = _mood(client)
    assert (far["disiplin"], far["mood"]) == (55, "sedih")
    # Bubu was fed today, so the picture is the worried one, not the hungry one.
    assert far["expression"] == "waspada"
    assert far["reasons"][0]["code"] == "fund_over"


def test_spending_before_any_income_is_not_held_against_the_user(client: TestClient) -> None:
    expense(client, 5_000_000, "2026-11-03")
    assert _mood(client)["disiplin"] == 100


def test_disiplin_starts_at_100_again_next_month(client: TestClient) -> None:
    income(client, 1_000_000, "2026-11-02")
    expense(client, 900_000, "2026-11-03")
    assert _mood(client)["disiplin"] < 100
    pin_today(client, D(2026, 12, 1))
    # December: the debt is carried, but no December money has been overspent.
    assert _mood(client)["disiplin"] == 100


def test_an_old_debt_in_a_pos_dana_is_not_punished_again(client: TestClient) -> None:
    """Review M1: last month's overspend cost Disiplin last month, and only then."""
    income(client, 1_000_000, "2026-10-02")
    expense(client, 2_000_000, "2026-10-10")  # Uang Merah ends October Rp1.400.000 short
    income(client, 1_000_000, "2026-11-02")  # Rp600.000 of November money
    assert _mood(client)["disiplin"] == 100

    expense(client, 1_000, "2026-11-03")
    small = _mood(client)
    assert (small["disiplin"], small["mood"]) == (100, "senang")
    assert "fund_over" not in _codes(small)

    expense(client, 599_000, "2026-11-04")  # exactly the November money
    assert _mood(client)["disiplin"] == 100
    expense(client, 1_000, "2026-11-05")  # Rp1.000 over it: one point, not the cap
    assert _mood(client)["disiplin"] == 99
    expense(client, 59_000, "2026-11-06")  # Rp60.000 over Rp600.000: 10 percent
    over = _mood(client)
    assert over["disiplin"] == 90
    reason = next(item for item in over["reasons"] if item["code"] == "fund_over")
    assert "Rp60.000" in reason["text"]


def test_money_left_over_from_last_month_still_counts(client: TestClient) -> None:
    income(client, 1_000_000, "2026-10-02")  # Uang Merah keeps its Rp600.000
    income(client, 1_000_000, "2026-11-02")
    expense(client, 1_200_000, "2026-11-03")
    assert _mood(client)["disiplin"] == 100
    expense(client, 120_000, "2026-11-04")  # 10 percent over Rp1.200.000
    assert _mood(client)["disiplin"] == 90


def test_emergency_transactions_never_lower_disiplin(client: TestClient) -> None:
    """The acceptance check of the phase (PRD F6 rule 3)."""
    income(client, 1_000_000, "2026-11-02")
    expense(client, 500_000, "2026-11-03")
    before = _mood(client)
    assert (before["disiplin"], before["support"]) == (100, None)

    expense(client, 9_000_000, "2026-11-04", category="Kesehatan", is_emergency=True)
    expense(client, 4_000_000, "2026-11-05", is_emergency=True)
    after = _mood(client)
    assert after["disiplin"] == before["disiplin"] == 100
    assert after["mood"] == "senang"
    # Bubu says something kind instead.
    assert after["support"]
    assert after["expression"] == "peduli"
    emergency = next(item for item in after["reasons"] if item["code"] == "emergency")
    assert emergency["tone"] == "support"
    assert "fund_over" not in _codes(after)

    # The same money without the flag does cost Disiplin, and flagging it gives it back.
    plain = expense(client, 4_000_000, "2026-11-06")
    assert _mood(client)["disiplin"] == 55
    flagged = client.patch(f"/api/transactions/{plain['id']}", json={"is_emergency": True})
    assert flagged.status_code == 200, flagged.text
    assert _mood(client)["disiplin"] == 100


def test_an_emergency_of_last_month_does_not_cost_disiplin_this_month(
    client: TestClient,
) -> None:
    income(client, 1_000_000, "2026-10-02")
    expense(client, 5_000_000, "2026-10-10", is_emergency=True)  # Uang Merah far below zero
    income(client, 1_000_000, "2026-11-02")
    expense(client, 500_000, "2026-11-03")
    # Without the emergency Uang Merah would hold Rp1.200.000: Rp500.000 is well within.
    assert _mood(client)["disiplin"] == 100
    expense(client, 760_000, "2026-11-04")  # Rp60.000 over Rp1.200.000: 5 percent
    assert _mood(client)["disiplin"] == 95


def test_a_missed_plan_contribution_lowers_disiplin_and_a_deposit_restores_it(
    client: TestClient,
) -> None:
    income(client, 5_000_000, "2026-11-02")
    plan = _plan(client)
    # A plan made this month has had no month to miss.
    assert _mood(client)["disiplin"] == 100
    _created_on(client, plan["id"], D(2026, 9, 1))
    missed = _mood(client)
    assert missed["disiplin"] == 90
    reason = next(item for item in missed["reasons"] if item["code"] == "plan_missed")
    assert "Dana Darurat" in reason["text"]

    _contribute(client, plan["id"], 100_000)
    paid = _mood(client)
    assert paid["disiplin"] == 100
    assert "plan_missed" not in _codes(paid)
    assert "plan_contributed" in [reason["code"] for reason in paid["reasons"]]


def test_contributions_offset_a_penalty_and_archived_plans_are_ignored(
    client: TestClient,
) -> None:
    income(client, 1_000_000, "2026-11-02")
    expense(client, 660_000, "2026-11-03")  # Uang Merah 10 percent over
    assert _mood(client)["disiplin"] == 90
    plan = _plan(client)
    _contribute(client, plan["id"], 50_000)
    assert _mood(client)["disiplin"] == 95

    old = _plan(client, name="Liburan")
    _created_on(client, old["id"], D(2026, 8, 1))
    assert _mood(client)["disiplin"] == 85
    archived = client.patch(f"/api/life-plans/{old['id']}", json={"status": "archived"})
    assert archived.status_code == 200, archived.text
    assert _mood(client)["disiplin"] == 95


def test_low_disiplin_alone_decides_the_mood(client: TestClient) -> None:
    income(client, 1_000_000, "2026-11-02")
    expense(client, 3_000_000, "2026-11-03")  # Uang Merah, capped: 45
    expense(client, 3_000_000, "2026-11-03", category="Pendidikan")  # Uang Biru
    mood = _mood(client)
    assert mood["disiplin"] < 40
    assert mood["mood"] == "marah"
    # Fed today all the same.
    assert mood["kenyang"] == 100


def _disiplin_and_mood(client: TestClient) -> tuple[int, str]:
    mood = _mood(client)
    assert mood["kenyang"] == 100  # fed today: only Disiplin can decide the mood
    return mood["disiplin"], mood["mood"]


def test_disiplin_boundaries_60_59_40_39(client: TestClient) -> None:
    """Below 60 is sedih, below 40 is marah (PRD F6 mood table)."""
    income(client, 1_000_000, "2026-11-02")  # Uang Merah Rp600.000, Uang Biru Rp200.000
    expense(client, 840_000, "2026-11-03")  # Uang Merah 40 percent over
    assert _disiplin_and_mood(client) == (60, "senang")
    expense(client, 6_000, "2026-11-03")  # 41 percent
    assert _disiplin_and_mood(client) == (59, "sedih")

    expense(client, 1_000_000, "2026-11-03")  # Uang Merah at its cap of 45 points
    assert _disiplin_and_mood(client) == (55, "sedih")
    expense(client, 230_000, "2026-11-03", category="Pendidikan")  # Uang Biru 15 percent over
    assert _disiplin_and_mood(client) == (40, "sedih")
    expense(client, 2_000, "2026-11-03", category="Pendidikan")  # 16 percent
    assert _disiplin_and_mood(client) == (39, "marah")


def test_disiplin_thresholds_come_from_the_settings(client: TestClient) -> None:
    income(client, 1_000_000, "2026-11-02")
    expense(client, 720_000, "2026-11-03")  # Uang Merah 20 percent over
    assert _disiplin_and_mood(client) == (80, "senang")

    def thresholds(sedih: int, marah: int) -> None:
        changed = client.put(
            "/api/settings", json={"mood": {"disiplin_sedih": sedih, "disiplin_marah": marah}}
        )
        assert changed.status_code == 200, changed.text

    thresholds(80, 79)
    assert _disiplin_and_mood(client) == (80, "senang")
    thresholds(81, 80)
    assert _disiplin_and_mood(client) == (80, "sedih")
    thresholds(90, 81)
    assert _disiplin_and_mood(client) == (80, "marah")
    thresholds(60, 40)
    assert _disiplin_and_mood(client) == (80, "senang")


def test_missed_plans_cost_at_most_30_and_contributions_give_at_most_15(
    client: TestClient,
) -> None:
    income(client, 1_000_000, "2026-11-02")
    expense(client, 720_000, "2026-11-03")  # Uang Merah 20 percent over
    assert _mood(client)["disiplin"] == 80
    plans = [_plan(client, name=f"Rencana {number}") for number in range(1, 6)]
    for plan in plans:
        _created_on(client, plan["id"], D(2026, 8, 1))
    # Five missed plans would be 50 points; the cap is 30.
    assert _mood(client)["disiplin"] == 50
    for plan in plans[:4]:
        _contribute(client, plan["id"], 10_000)
    # One plan still missed (10); four paid would be 20 points back, the cap is 15.
    assert _mood(client)["disiplin"] == 85


def test_a_back_dated_contribution_of_last_month_clears_the_missed_plan(
    client: TestClient,
) -> None:
    income(client, 1_000_000, "2026-10-02")
    income(client, 1_000_000, "2026-11-02")
    plan = _plan(client)
    _created_on(client, plan["id"], D(2026, 8, 1))
    assert _mood(client)["disiplin"] == 90
    paid = client.post(
        f"/api/life-plans/{plan['id']}/contributions",
        json={"amount": 50_000, "date": "2026-10-20"},
    )
    assert paid.status_code == 201, paid.text
    mood = _mood(client)
    # Paid last month: not missed, and no bonus either, which is for this month's deposits.
    assert mood["disiplin"] == 100
    assert "plan_missed" not in _codes(mood)
    assert "plan_contributed" not in _codes(mood)


# --- reasons ------------------------------------------------------------------------------


def test_reasons_are_at_most_three_warm_and_in_bubus_voice(client: TestClient) -> None:
    income(client, 1_000_000, "2026-11-02")
    expense(client, 700_000, "2026-11-03")
    expense(client, 100_000, "2026-11-03", is_emergency=True)
    plan = _plan(client)
    _contribute(client, plan["id"], 10_000)
    old = _plan(client, name="Menikah")
    _created_on(client, old["id"], D(2026, 8, 1))
    mood = _mood(client)
    assert len(mood["reasons"]) == 3
    # The things that need attention come first.
    assert _codes(mood)[:2] == ["fund_over", "plan_missed"]
    for text in [mood["message"], mood["support"], *[item["text"] for item in mood["reasons"]]]:
        assert text
        assert "{nama}" not in text
        lowered = text.lower()
        assert "ferra" not in lowered
        for harsh in ("boros", "malas", "payah", "gagal", "bodoh", "malu"):
            assert harsh not in lowered
    assert any("Bubu" in item["text"] for item in mood["reasons"])


def test_an_empty_book_gets_a_welcome_that_fits_its_reason(client: TestClient) -> None:
    # E2E finding B6: "Nyam! Catatanmu rapi." above "the bowl is still empty".
    for offset in range(3):
        _day(client, offset)
        mood = _mood(client)
        assert (mood["mood"], _codes(mood)) == ("senang", ["new_bowl"])
        assert mood["message"] in {
            "Halo, aku Bubu! Mangkukku masih kosong, nih. Yuk isi dengan catatan pertamamu.",
            "Selamat datang! Bubu sudah siap menemani. "
            "Satu catatan pertama, dan kita mulai bareng.",
        }
        assert "rapi" not in mood["message"] and "kenyang" not in mood["message"].lower()
        assert client.get("/api/dashboard").json()["mood"]["message"] == mood["message"]
    # Still nothing after a few days: the usual sedih line, with the matching reason.
    _day(client, 3)
    waiting = _mood(client)
    assert (waiting["mood"], _codes(waiting)) == ("sedih", ["never_recorded"])
    assert "kosong" not in waiting["message"] or "Mangkuk" in waiting["message"]
    # The first record brings the usual senang lines back.
    _feed(client, _day(client, 3))
    fed = _mood(client)
    assert fed["mood"] == "senang"
    assert fed["message"] in {
        "Nyam! Catatanmu rapi. Bubu bangga sampai mendengkur.",
        "Miaw! Perut kenyang, hati tenang. Yuk lihat kabar uangmu hari ini.",
    }


def test_a_pack_can_bring_its_own_welcome() -> None:
    state = mood_service.MoodState(
        date=TODAY,
        mood=Mood.SENANG,
        kenyang=100,
        disiplin=100,
        streak=0,
        days_without_record=0,
        recorded_today=False,
        checkin=None,
        expression="senang",
        reasons=[],
        has_emergency=False,
        never_recorded=True,
    )
    assert mood_service._message(None, state, "Oren").startswith(("Halo, aku Oren!", "Selamat"))


def test_the_message_of_the_day_is_stable(client: TestClient) -> None:
    first = _mood(client)["message"]
    assert first
    assert _mood(client)["message"] == first
    assert client.get("/api/dashboard").json()["mood"]["message"] == first


# --- snapshots ----------------------------------------------------------------------------


def test_one_snapshot_per_day_plus_one_per_change_of_mood(client: TestClient) -> None:
    _feed(client)
    for _ in range(3):
        _mood(client)
        client.get("/api/dashboard")
    assert _count(client, MoodSnapshot) == 1

    # The meters move, the mood does not: the row of the day follows.
    income(client, 1_000_000, "2026-11-02")
    expense(client, 650_000, "2026-11-03")  # with the first record: Rp60.000 over
    assert _mood(client)["disiplin"] == 90
    assert _count(client, MoodSnapshot) == 1

    day = _day(client, 7)
    assert _mood(client)["mood"] == "marah"
    _mood(client)
    assert _count(client, MoodSnapshot) == 2
    _feed(client, day)
    assert _mood(client)["mood"] == "senang"
    with client.app.state.session_factory() as session:  # type: ignore[attr-defined]
        rows = session.execute(
            select(
                MoodSnapshot.date,
                MoodSnapshot.mood,
                MoodSnapshot.kenyang,
                MoodSnapshot.disiplin,
                MoodSnapshot.streak,
            ).order_by(MoodSnapshot.id)
        ).all()
        reasons = session.scalars(select(MoodSnapshot.reasons).order_by(MoodSnapshot.id)).all()
    assert [tuple(row) for row in rows] == [
        (TODAY, "senang", 100, 90, 1),
        (day, "marah", 0, 90, 0),
        (day, "senang", 100, 89, 1),
    ]
    assert all(isinstance(item, list) and item for item in reasons)
    assert set(reasons[0][0]) == {"code", "tone", "text"}


# --- milestones ---------------------------------------------------------------------------


def test_plan_milestones_are_offered_until_marked_as_seen(client: TestClient) -> None:
    income(client, 50_000_000, "2026-11-02")
    plan = _plan(client)  # target Rp1.000.000
    assert _mood(client)["celebrations"] == []
    _contribute(client, plan["id"], 240_000)
    assert _mood(client)["celebrations"] == []
    _contribute(client, plan["id"], 10_000)
    party = _mood(client)["celebrations"]
    assert [(item["plan_id"], item["percent"]) for item in party] == [(plan["id"], 25)]
    assert "Dana Darurat" in party[0]["text"]
    # Still there on the next read, and on the dashboard, until the frontend says so.
    assert client.get("/api/dashboard").json()["mood"]["celebrations"] == party

    seen = client.post("/api/mood/celebrations/seen", json={"plan_id": plan["id"], "percent": 25})
    assert seen.status_code == 200, seen.text
    assert seen.json() == {"plan_id": plan["id"], "seen_percent": 25}
    assert _mood(client)["celebrations"] == []

    # Two steps at once: only the highest one is celebrated.
    _contribute(client, plan["id"], 550_000)
    assert [item["percent"] for item in _mood(client)["celebrations"]] == [75]
    # A milestone that is not reached yet cannot be marked ahead.
    ahead = client.post("/api/mood/celebrations/seen", json={"plan_id": plan["id"], "percent": 100})
    assert ahead.json()["seen_percent"] == 75
    assert _mood(client)["celebrations"] == []
    _contribute(client, plan["id"], 200_000)
    done = _mood(client)["celebrations"]
    assert [item["percent"] for item in done] == [100]
    assert "Tercapai" in done[0]["text"]


def test_a_milestone_that_drops_and_returns_is_not_celebrated_twice(client: TestClient) -> None:
    income(client, 50_000_000, "2026-11-02")
    plan = _plan(client)  # target Rp1.000.000
    _contribute(client, plan["id"], 300_000)
    deposit = client.post(f"/api/life-plans/{plan['id']}/contributions", json={"amount": 200_000})
    assert deposit.status_code == 201, deposit.text
    assert [item["percent"] for item in _mood(client)["celebrations"]] == [50]
    seen = client.post("/api/mood/celebrations/seen", json={"plan_id": plan["id"], "percent": 50})
    assert seen.status_code == 200, seen.text

    removed = client.delete(f"/api/transactions/{deposit.json()['transaction']['id']}")
    assert removed.status_code in (200, 204), removed.text
    assert _mood(client)["celebrations"] == []
    _contribute(client, plan["id"], 200_000)  # 50 percent again
    assert _mood(client)["celebrations"] == []
    _contribute(client, plan["id"], 250_000)  # a new step is still celebrated
    assert [item["percent"] for item in _mood(client)["celebrations"]] == [75]


def test_celebration_seen_rejects_bad_requests(client: TestClient) -> None:
    plan = _plan(client)
    for payload in (
        {"plan_id": plan["id"], "percent": 30},
        {"plan_id": plan["id"]},
        {"plan_id": "1", "percent": 25},
        {"plan_id": 0, "percent": 25},
        {"plan_id": plan["id"], "percent": 25, "extra": 1},
    ):
        response = client.post("/api/mood/celebrations/seen", json=payload)
        assert response.status_code == 422, payload
    missing = client.post("/api/mood/celebrations/seen", json={"plan_id": 999, "percent": 25})
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Rencana tidak ditemukan."


def test_the_emergency_sum_reads_only_emergency_rows(session: Session) -> None:
    """Phase 5 M2: the sum used to walk every spending row of the whole history."""
    statement = mood_service.emergency_before_query(dt.date(2026, 11, 1))
    compiled = statement.compile(session.get_bind(), compile_kwargs={"literal_binds": True})
    plan = " | ".join(
        str(row[-1]) for row in session.execute(sql_text(f"EXPLAIN QUERY PLAN {compiled}"))
    )
    assert "ix_transactions_is_emergency_date" in plan, plan
    assert "SCAN transactions" not in plan, plan
