"""Bubu's mood engine (PRD F6, build spec 7.4).

Two meters, 0 to 100:

- Kenyang: 100 on a day with a record, then it drops evenly and is empty on the day
  Bubu turns marah. A "record" is a row in `daily_checkins` (`services/checkins.py`):
  the day the user recorded or imported something, or said `no_transaction_today`.
- Disiplin: 100 at the start of each month, minus Pos Dana that are over their money
  (in proportion to the overspend) and plans without a contribution, plus a little
  for contributions made this month. Transactions flagged Darurat are left out of
  every penalty.

Bubu never dies and nothing is lost: one record refills Kenyang.

Everything takes `today` as an argument; nothing here reads the clock.
"""

import logging
import threading
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from sqlalchemy import Select, case, func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from bububook.core.db import local_date
from bububook.models import Fund, LifePlan, MoodSnapshot, Setting, Transaction
from bububook.models.enums import CheckinKind, LifePlanStatus, Mood, TransactionType
from bububook.services import app_settings, mascots
from bububook.services import plans as plan_service
from bububook.services.checkins import RecordDays, record_days
from bububook.services.errors import NotFoundError
from bububook.services.funds import FundSummary, fund_summary, previous_month_start
from bububook.services.ledger import SPENDING_TYPES
from bububook.services.money import TOTAL_BASIS_POINTS, format_rupiah
from bububook.services.strategies import Timeline, load_timeline
from bububook.services.transactions import month_range

MILESTONES = (25, 50, 75, 100)

# Disiplin points.
FUND_PENALTY_CAP = 45  # one Pos Dana, however far over
PLAN_MISSED_PENALTY = 10
PLAN_MISSED_CAP = 30
PLAN_BONUS = 5
PLAN_BONUS_CAP = 15

STREAK_REASON_FROM = 3
TOP_REASONS = 3
DEFAULT_NAME = "Bubu"

# The day the mood engine first ran: a fresh install is not "days without a record".
KEY_STARTED_ON = "mood.started_on"
# Highest milestone already celebrated, per plan: `mood.milestone.<plan id>`.
KEY_MILESTONE = "mood.milestone."

_SNAPSHOT_LOCK = threading.Lock()

logger = logging.getLogger(__name__)

MOOD_ORDER = {Mood.SENANG: 0, Mood.SEDIH: 1, Mood.MARAH: 2}

TONE_POSITIVE = "positive"
TONE_NEUTRAL = "neutral"
TONE_WARNING = "warning"
TONE_SUPPORT = "support"

# Speech bubble lines used when the pack brings none. `{nama}` is the mascot's name.
DEFAULT_MESSAGES: dict[str, list[str]] = {
    "senang": [
        "Nyam! Catatanmu rapi. {nama} bangga sampai mendengkur.",
        "Miaw! Perut kenyang, hati tenang. Yuk lihat kabar uangmu hari ini.",
    ],
    "sedih": [
        "{nama} kangen kabar keuanganmu. Cerita sedikit, yuk?",
        "Mangkuk {nama} mulai sepi. Satu catatan kecil saja sudah bikin semangat lagi.",
    ],
    "marah": [
        "{nama} ngambek kecil karena lama tidak ditengok, tapi tetap sayang. "
        "Catat satu saja, langsung baikan.",
    ],
    "peduli": [
        "Yang penting kamu sehat dan aman dulu. Rencana bisa kita atur ulang bareng nanti.",
    ],
    "waspada": [
        "Ada Pos Dana yang kelewat jatah. Tenang, kita cek bareng pelan-pelan.",
    ],
    # An empty book: nothing was ever recorded, so there is nothing to praise yet.
    "baru": [
        "Halo, aku {nama}! Mangkukku masih kosong, nih. Yuk isi dengan catatan pertamamu.",
        "Selamat datang! {nama} sudah siap menemani. Satu catatan pertama, dan kita mulai bareng.",
    ],
}
# The message key of a book without any record. A pack may bring its own lines for it.
WELCOME_KEY = "baru"

SUPPORT_TEXT = (
    "Ada pengeluaran darurat bulan ini. Yang penting kamu sehat dan aman dulu. "
    "Pengeluaran itu tidak mengurangi Disiplin sedikit pun, {nama} janji."
)

MILESTONE_TEXT = {
    25: "Seperempat jalan! Rencana {rencana} sudah 25%. {nama} joget kecil dulu.",
    50: "Setengah jalan! Rencana {rencana} sudah 50%. {nama} minta tos!",
    75: "Tinggal sedikit lagi! Rencana {rencana} sudah 75%. {nama} sudah siapkan pita.",
    100: "Tercapai! Rencana {rencana} sudah 100%. {nama} bangga sekali padamu.",
}


# ---------------------------------------------------------------------------
# Disiplin
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FundOver:
    key: str
    name: str
    over: int
    penalty: int


@dataclass(frozen=True, slots=True)
class Discipline:
    score: int
    overs: list[FundOver] = field(default_factory=list)
    missed_plans: list[str] = field(default_factory=list)
    contributed_plans: int = 0
    emergency_count: int = 0
    # True when some Pos Dana was used this month and none is over.
    all_within: bool = False


def fund_penalty(over: int, budget: int) -> int:
    """Points for one Pos Dana: one per percent over its money, at most the cap."""
    if over <= 0:
        return 0
    if budget <= 0:
        return FUND_PENALTY_CAP
    return min(FUND_PENALTY_CAP, max(1, over * 100 // budget))


def emergency_before_query(month_start: date) -> Select[int, str, int]:
    """Darurat spending before a month, summed per fund.

    Served by `ix_transactions_is_emergency_date`: only the Darurat rows are read, not
    every spending row of the history (`test_mood.py` checks the plan on SQLite).
    """
    return (
        select(Fund.strategy_id, Fund.key, func.sum(Transaction.amount))
        .join(Fund, Fund.id == Transaction.fund_id)
        .where(
            Transaction.type.in_(SPENDING_TYPES),
            Transaction.is_emergency.is_(True),
            Transaction.date < month_start,
        )
        .group_by(Fund.strategy_id, Fund.key)
    )


def _emergency_before(
    session: Session, timeline: Timeline, index: int, month_start: date
) -> dict[str, int]:
    """Darurat spending of earlier months, per fund key of version `index`.

    It lowered what a carry-over fund brought into this month. Giving it back keeps an
    emergency from costing Disiplin a month later.
    """
    back: dict[str, int] = defaultdict(int)
    rows = session.execute(emergency_before_query(month_start)).all()
    for strategy_id, key, total in rows:
        source = timeline.index_of(strategy_id)
        if source is None or source > index:
            continue
        target = key if source == index else timeline.carry_target(source, index, key)
        back[target] += -int(total or 0)
    return back


def _fund_overs(
    session: Session, summary: FundSummary, timeline: Timeline, month_start: date
) -> tuple[list[FundOver], bool]:
    index = timeline.index_at(month_start)
    emergency_back: dict[str, int] = {}
    if index is not None and any(fund.carry_over for fund in summary.funds):
        emergency_back = _emergency_before(session, timeline, index, month_start)
    overs: list[FundOver] = []
    any_used = False
    for fund in summary.funds:
        # Darurat spending is left out on both sides: it is not "used", and what it
        # took out of the fund in earlier months is put back.
        used = fund.used - fund.used_emergency
        any_used = any_used or used > 0
        carried = fund.carry_in + (emergency_back.get(fund.key, 0) if fund.carry_over else 0)
        # A debt carried in from an earlier month was that month's overspend and cost
        # Disiplin then. It is not counted again: this month's spending is measured
        # against this month's money, plus whatever was really left over.
        budget = max(carried, 0) + fund.allocated
        if budget <= 0:
            # No money has come in to measure against (for example before the first
            # income of the month): nothing to hold against the user yet.
            continue
        over = used - budget
        if over > 0:
            overs.append(FundOver(fund.key, fund.name, over, fund_penalty(over, budget)))
    overs.sort(key=lambda item: (-item.penalty, -item.over, item.key))
    return overs, any_used and not overs


def _plan_tally(session: Session, plans: Sequence[LifePlan], today: date) -> tuple[list[str], int]:
    """(plans with no contribution last month nor this month, plans paid into this month)."""
    this_start = today.replace(day=1)
    prev_start = previous_month_start(this_start)
    next_start = month_range(f"{today:%Y-%m}")[1]
    in_this_month = case((Transaction.date >= this_start, 1), else_=0)
    counts = {
        plan_id: (int(this_month or 0), int(both or 0))
        for plan_id, this_month, both in session.execute(
            select(Transaction.life_plan_id, func.sum(in_this_month), func.count())
            .where(
                Transaction.type == TransactionType.SETORAN,
                Transaction.life_plan_id.is_not(None),
                Transaction.date >= prev_start,
                Transaction.date < next_start,
            )
            .group_by(Transaction.life_plan_id)
        ).all()
    }
    missed: list[str] = []
    contributed = 0
    for plan in plans:
        if plan.status == LifePlanStatus.ARCHIVED:
            continue
        this_month, both = counts.get(plan.id, (0, 0))
        if this_month > 0:
            contributed += 1
        elif (
            plan.status == LifePlanStatus.ACTIVE
            and both == 0
            and plan.saved_amount < plan.target_amount
            # A plan made this month has had no month to miss yet.
            and local_date(plan.created_at) < this_start
        ):
            missed.append(plan.name)
    return missed, contributed


def discipline(
    session: Session,
    today: date,
    *,
    plans: Sequence[LifePlan],
    summary: FundSummary | None = None,
    timeline: Timeline | None = None,
) -> Discipline:
    """Disiplin for the month of `today`. `summary` must be that month's, when given."""
    month = f"{today:%Y-%m}"
    start, end = month_range(month)
    timeline = timeline or load_timeline(session)
    if summary is None or summary.month != month:
        summary = fund_summary(session, month, timeline=timeline)
    overs, all_within = _fund_overs(session, summary, timeline, start)
    missed, contributed = _plan_tally(session, plans, today)
    emergency_count = session.scalar(
        select(func.count())
        .select_from(Transaction)
        .where(
            Transaction.is_emergency.is_(True),
            Transaction.date >= start,
            Transaction.date < end,
        )
    )
    penalty = sum(item.penalty for item in overs)
    penalty += min(PLAN_MISSED_CAP, PLAN_MISSED_PENALTY * len(missed))
    bonus = min(PLAN_BONUS_CAP, PLAN_BONUS * contributed)
    return Discipline(
        score=max(0, min(100, 100 - penalty + bonus)),
        overs=overs,
        missed_plans=missed,
        contributed_plans=contributed,
        emergency_count=int(emergency_count or 0),
        all_within=all_within,
    )


# ---------------------------------------------------------------------------
# Mood
# ---------------------------------------------------------------------------


def kenyang_for(days_without: int, marah_days: int) -> int:
    """100 on a day with a record; empty on the day Bubu turns marah."""
    return max(0, 100 - days_without * 100 // max(marah_days, 1))


def mood_by_days(days_without: int, thresholds: app_settings.UserSettings) -> Mood:
    if days_without >= thresholds.marah_days:
        return Mood.MARAH
    if days_without >= thresholds.sedih_days:
        return Mood.SEDIH
    return Mood.SENANG


def mood_by_disiplin(score: int, thresholds: app_settings.UserSettings) -> Mood:
    if score < thresholds.disiplin_marah:
        return Mood.MARAH
    if score < thresholds.disiplin_sedih:
        return Mood.SEDIH
    return Mood.SENANG


def worse(first: Mood, second: Mood) -> Mood:
    return first if MOOD_ORDER[first] >= MOOD_ORDER[second] else second


@dataclass(frozen=True, slots=True)
class Reason:
    code: str
    tone: str
    text: str
    weight: int = 0

    def as_json(self) -> dict[str, str]:
        return {"code": self.code, "tone": self.tone, "text": self.text}


def _kenyang_reason(
    days: RecordDays, days_without: int, thresholds: app_settings.UserSettings
) -> Reason:
    if days.today_kind == CheckinKind.RECORDED:
        return Reason(
            "recorded_today",
            TONE_POSITIVE,
            "Nyam! Hari ini kamu sudah mencatat. Perut {nama} penuh, hatinya ikut senang.",
            60,
        )
    if days.today_kind == CheckinKind.NO_TRANSACTION_TODAY:
        return Reason(
            "checked_in_today",
            TONE_POSITIVE,
            "Hari ini memang tidak ada transaksi, dan kamu tetap mampir memberi kabar. "
            "{nama} suka ditengok begitu.",
            55,
        )
    if days.last is None:
        if days_without >= thresholds.sedih_days:
            return Reason(
                "never_recorded",
                TONE_WARNING,
                "Mangkuk {nama} masih kosong sejak awal. Yuk isi dengan catatan pertamamu, "
                "sekecil apa pun boleh.",
                1000 if days_without >= thresholds.marah_days else 500,
            )
        return Reason(
            "new_bowl",
            TONE_NEUTRAL,
            "Mangkuk {nama} masih baru dan belum terisi. Yuk mulai dengan catatan pertamamu.",
            58,
        )
    if days_without >= thresholds.marah_days:
        return Reason(
            "no_record_long",
            TONE_WARNING,
            f"Sudah {days_without} hari {{nama}} menunggu di depan mangkuk kosong. "
            "Ngambeknya cuma sebentar, kok: satu catatan saja langsung baikan.",
            1000,
        )
    if days_without >= thresholds.sedih_days:
        return Reason(
            "no_record",
            TONE_WARNING,
            f"Sudah {days_without} hari belum ada catatan. Perut {{nama}} mulai keroncongan, "
            "dan satu catatan kecil saja sudah bikin kenyang lagi.",
            500,
        )
    return Reason(
        "recorded_recently",
        TONE_NEUTRAL,
        f"Catatan terakhirmu {days_without} hari lalu. Mangkuk {{nama}} masih ada isinya, "
        "tapi camilan baru selalu disambut.",
        58,
    )


def _reasons(
    days: RecordDays,
    days_without: int,
    result: Discipline,
    thresholds: app_settings.UserSettings,
) -> list[Reason]:
    reasons = [_kenyang_reason(days, days_without, thresholds)]
    for item in result.overs:
        reasons.append(
            Reason(
                "fund_over",
                TONE_WARNING,
                f"{item.name} kelewat {format_rupiah(item.over)} dari jatahnya bulan ini. "
                "Tidak apa-apa, yuk kita intip bareng mana yang bisa direm.",
                100 + item.penalty * 10,
            )
        )
    if result.missed_plans:
        count = len(result.missed_plans)
        subject = f"rencana {result.missed_plans[0]}" if count == 1 else f"{count} rencanamu"
        reasons.append(
            Reason(
                "plan_missed",
                TONE_WARNING,
                f"Setoran untuk {subject} belum sempat masuk sejak bulan lalu. "
                "Pelan-pelan saja, setoran kecil bulan ini sudah bikin {nama} lega.",
                100 + min(PLAN_MISSED_CAP, PLAN_MISSED_PENALTY * count) * 10,
            )
        )
    if result.emergency_count:
        reasons.append(Reason("emergency", TONE_SUPPORT, SUPPORT_TEXT, 90))
    if result.contributed_plans:
        reasons.append(
            Reason(
                "plan_contributed",
                TONE_POSITIVE,
                "Setoran rencana bulan ini sudah masuk. {nama} ikut menjaga mimpimu "
                "sampai garis finis.",
                50,
            )
        )
    if days.streak >= STREAK_REASON_FROM:
        reasons.append(
            Reason(
                "streak",
                TONE_POSITIVE,
                f"Sudah {days.streak} hari berturut-turut kamu memberi kabar. "
                "{nama} sampai hafal jam makannya.",
                45,
            )
        )
    if result.all_within:
        reasons.append(
            Reason(
                "funds_within",
                TONE_POSITIVE,
                "Semua Pos Dana masih dalam jatahnya. {nama} mendengkur bangga.",
                40,
            )
        )
    reasons.sort(key=lambda reason: -reason.weight)
    return reasons[:TOP_REASONS]


@dataclass(frozen=True, slots=True)
class MoodState:
    date: date
    mood: Mood
    kenyang: int
    disiplin: int
    streak: int
    days_without_record: int
    recorded_today: bool
    checkin: CheckinKind | None
    # Which picture fits best: a mood, or `peduli` / `waspada` when the pack has them.
    expression: str
    reasons: list[Reason]
    has_emergency: bool
    # No day with a record yet (a fresh install): Bubu welcomes instead of praising.
    never_recorded: bool = False


def _started_on(session: Session, today: date) -> date:
    """The first day the engine ran, remembered. Never later than today."""
    row = session.scalars(select(Setting).where(Setting.key == KEY_STARTED_ON)).first()
    if row is not None:
        try:
            return min(date.fromisoformat(row.value), today)
        except ValueError:
            row.value = today.isoformat()
            return today
    try:
        with session.begin_nested():
            session.add(Setting(key=KEY_STARTED_ON, value=today.isoformat()))
    except DBAPIError:
        # Another request wrote it just now, or the database cannot be written at all
        # (opened read-only). Reading the mood must work either way.
        pass
    return today


def compute_mood(
    session: Session,
    today: date,
    *,
    plans: Sequence[LifePlan] | None = None,
    summary: FundSummary | None = None,
    timeline: Timeline | None = None,
) -> MoodState:
    thresholds = app_settings.read_settings(session)
    days = record_days(session, today)
    since = days.last if days.last is not None else _started_on(session, today)
    days_without = max((today - since).days, 0)
    if plans is None:
        plans = plan_service.list_plans(session)
    result = discipline(session, today, plans=plans, summary=summary, timeline=timeline)

    from_days = mood_by_days(days_without, thresholds)
    from_disiplin = mood_by_disiplin(result.score, thresholds)
    mood = worse(from_days, from_disiplin)

    expression = mood.value
    if mood == Mood.SENANG:
        if result.emergency_count:
            expression = "peduli"
        elif result.overs:
            expression = "waspada"
    elif mood == Mood.SEDIH and from_days == Mood.SENANG:
        # Bubu is fed; it is a Pos Dana or a plan that worries him.
        expression = "waspada"

    return MoodState(
        date=today,
        mood=mood,
        kenyang=kenyang_for(days_without, thresholds.marah_days),
        disiplin=result.score,
        streak=days.streak,
        days_without_record=days_without,
        recorded_today=days.today_kind is not None,
        checkin=days.today_kind,
        expression=expression,
        reasons=_reasons(days, days_without, result, thresholds),
        has_emergency=result.emergency_count > 0,
        never_recorded=days.last is None,
    )


# ---------------------------------------------------------------------------
# Snapshots
# ---------------------------------------------------------------------------


def remember(session: Session, state: MoodState, reasons: list[dict[str, str]]) -> None:
    """Keep the day in `mood_snapshots`: one row per day, one more per change of mood.

    While the mood stays the same the newest row of the day follows the meters.
    The dashboard and the mood endpoint may ask at the same moment, so the check and
    the write happen under one lock (the app is a single process).

    Reading the mood writes this row, but it must not depend on it: when the database
    cannot be written (a read-only folder, a backup opened to look at) the write is
    given up and the mood is still answered.
    """
    try:
        _write_snapshot(session, state, reasons)
    except DBAPIError as exc:
        session.rollback()
        logger.warning("mood: snapshot not saved (%s)", type(exc).__name__)


def _write_snapshot(session: Session, state: MoodState, reasons: list[dict[str, str]]) -> None:
    with _SNAPSHOT_LOCK:
        latest = session.scalars(
            select(MoodSnapshot)
            .where(MoodSnapshot.date == state.date)
            .order_by(MoodSnapshot.id.desc())
            .limit(1)
        ).first()
        if latest is None or latest.mood != state.mood:
            session.add(
                MoodSnapshot(
                    date=state.date,
                    mood=state.mood,
                    kenyang=state.kenyang,
                    disiplin=state.disiplin,
                    streak=state.streak,
                    reasons=reasons,
                )
            )
        elif (latest.kenyang, latest.disiplin, latest.streak, latest.reasons) != (
            state.kenyang,
            state.disiplin,
            state.streak,
            reasons,
        ):
            latest.kenyang = state.kenyang
            latest.disiplin = state.disiplin
            latest.streak = state.streak
            latest.reasons = reasons
        session.commit()


# ---------------------------------------------------------------------------
# Milestones (PRD F6 rule 5)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Celebration:
    plan_id: int
    plan_name: str
    percent: int
    text: str


def reached_milestone(plan: LifePlan) -> int:
    """The highest of 25, 50, 75, 100 that the plan has reached, or 0."""
    if plan.target_amount <= 0:
        return 0
    progress = plan.saved_amount * TOTAL_BASIS_POINTS // plan.target_amount
    return max((step for step in MILESTONES if progress >= step * 100), default=0)


def _seen_milestones(session: Session) -> dict[int, int]:
    seen: dict[int, int] = {}
    rows = session.execute(
        select(Setting.key, Setting.value).where(Setting.key.startswith(KEY_MILESTONE))
    ).all()
    for key, value in rows:
        try:
            seen[int(key[len(KEY_MILESTONE) :])] = int(value)
        except ValueError:
            continue
    return seen


def pending_celebrations(
    session: Session, plans: Sequence[LifePlan], name: str = DEFAULT_NAME
) -> list[Celebration]:
    """Milestones not shown yet: for each plan only the highest one it has reached."""
    seen = _seen_milestones(session)
    result: list[Celebration] = []
    for plan in plans:
        if plan.status == LifePlanStatus.ARCHIVED:
            continue
        reached = reached_milestone(plan)
        if reached > seen.get(plan.id, 0):
            text = MILESTONE_TEXT[reached].replace("{rencana}", plan.name)
            result.append(Celebration(plan.id, plan.name, reached, text.replace("{nama}", name)))
    return result


def mark_milestone_seen(session: Session, plan_id: int, percent: int) -> int:
    """The celebration was shown. Returns the highest milestone now marked as seen."""
    plan = session.get(LifePlan, plan_id)
    if plan is None:
        raise NotFoundError("Rencana tidak ditemukan.")
    key = f"{KEY_MILESTONE}{plan.id}"
    row = session.scalars(select(Setting).where(Setting.key == key)).first()
    try:
        current = int(row.value) if row is not None else 0
    except ValueError:
        current = 0
    # A milestone the plan has not reached cannot be marked ahead of time.
    target = max(current, min(percent, reached_milestone(plan)))
    if row is None:
        session.add(Setting(key=key, value=str(target)))
    else:
        row.value = str(target)
    session.commit()
    return target


# ---------------------------------------------------------------------------
# The answer for the API
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class MascotView:
    pack: str
    name: str
    asset_url: str
    mood_asset_url: str
    avatar_url: str
    # The clip that goes with `asset_url`, when the pack has one.
    animation_url: str | None = None
    transparent: bool = False


@dataclass(frozen=True, slots=True)
class MoodView:
    state: MoodState
    reasons: list[dict[str, str]]
    message: str
    support: str | None
    mascot: MascotView | None
    celebrations: list[Celebration]


def _message(pack: mascots.MascotPack | None, state: MoodState, name: str) -> str:
    """Bubu's line for the speech bubble: the pack's own, else the built-in one.

    Picked by the date, so it stays the same all day and tests can predict it.
    A book that never had a record gets the welcome line while Bubu is still content:
    "Catatanmu rapi" next to "the bowl is still empty" would contradict itself. The
    built-in welcome goes before the pack's `senang` lines for the same reason.
    """
    own = pack.messages if pack is not None else {}
    candidates: list[list[str] | None] = []
    if state.never_recorded and state.expression == Mood.SENANG.value:
        candidates += [own.get(WELCOME_KEY), DEFAULT_MESSAGES[WELCOME_KEY]]
    for source in (own, DEFAULT_MESSAGES):
        candidates += [source.get(key) for key in (state.expression, state.mood.value)]
    for lines in candidates:
        if lines:
            return lines[state.date.toordinal() % len(lines)].replace("{nama}", name)
    return ""


def read_mood(
    session: Session,
    *,
    today: date,
    mascots_dir: Path,
    summary: FundSummary | None = None,
    timeline: Timeline | None = None,
    plans: Sequence[LifePlan] | None = None,
) -> MoodView:
    """Mood, meters, streak, reasons, the mascot picture, and waiting celebrations.

    Also keeps today's snapshot current, so this commits.
    """
    if plans is None:
        plans = plan_service.list_plans(session)
    state = compute_mood(session, today, plans=plans, summary=summary, timeline=timeline)
    pack = mascots.active_pack(mascots_dir, app_settings.read_settings(session).mascot_pack)
    name = pack.name if pack is not None else DEFAULT_NAME
    reasons = [
        {**reason.as_json(), "text": reason.text.replace("{nama}", name)}
        for reason in state.reasons
    ]
    remember(session, state, reasons)
    mascot: MascotView | None = None
    if pack is not None:
        mood_file = pack.file_for(state.mood.value)
        shown = pack.resolve(state.expression, fallback=state.mood.value)
        mascot = MascotView(
            pack=pack.id,
            name=pack.name,
            asset_url=mascots.asset_url(pack, shown.image),
            mood_asset_url=mascots.asset_url(pack, mood_file),
            avatar_url=mascots.asset_url(pack, pack.file_for("avatar")),
            animation_url=(
                mascots.asset_url(pack, shown.animation) if shown.animation is not None else None
            ),
            transparent=pack.transparent,
        )
    return MoodView(
        state=state,
        reasons=reasons,
        message=_message(pack, state, name),
        support=SUPPORT_TEXT.replace("{nama}", name) if state.has_emergency else None,
        mascot=mascot,
        celebrations=pending_celebrations(session, plans, name),
    )
