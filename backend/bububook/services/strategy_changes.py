"""Saving a new allocation strategy version, and resetting to the original template.

A change never edits an existing version: it adds a row with `effective_from`, so the
months before it keep the strategy they were recorded with.
"""

import json
import re
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from bububook.models import AllocationStrategy, Category, Fund, LifePlan, Setting
from bububook.models.enums import CategoryKind
from bububook.schemas.strategies import FundInput, StrategyCreate
from bububook.services.errors import InvalidInputError
from bububook.services.ledger import resync_from
from bububook.services.money import TOTAL_BASIS_POINTS, format_percent
from bububook.services.strategies import (
    CATMAP_PREFIX,
    KEYMAP_PREFIX,
    get_active_strategy,
    resolve_fund,
)
from bububook.services.strategy_templates import (
    DEFAULT_TEMPLATE_KEY,
    STRATEGY_TEMPLATES,
    StrategyTemplate,
)

MIN_FUNDS = 2
MAX_FUNDS = 8
CUSTOM_NAME = "Bebas"


@dataclass(frozen=True, slots=True)
class _FundSpec:
    key: str
    name: str
    percent: int
    color: str | None
    icon: str | None
    carry_over: bool


def _slug(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_")[:32] or "pos"
    key, number = base, 2
    while key in taken:
        key = f"{base}_{number}"
        number += 1
    return key


def _from_inputs(inputs: list[FundInput], current: AllocationStrategy | None) -> list[_FundSpec]:
    """A fund sent without a key is the current fund of the same name, when there is one.

    Only a name that is new gets a new key, so a client that leaves `key` out does not
    turn every fund into a new one (and send its categories and balance elsewhere).
    """
    taken = {fund.key for fund in inputs if fund.key}
    by_name = {fund.name.casefold(): fund.key for fund in current.funds} if current else {}
    specs: list[_FundSpec] = []
    for fund in inputs:
        key = fund.key
        if not key:
            known = by_name.get(fund.name.casefold())
            key = known if known and known not in taken else _slug(fund.name, taken)
            taken.add(key)
        specs.append(
            _FundSpec(key, fund.name, fund.percent, fund.color, fund.icon, fund.carry_over)
        )
    return specs


def _from_template(template: StrategyTemplate) -> list[_FundSpec]:
    return [
        _FundSpec(fund.key, fund.name, fund.percent, fund.color, fund.icon, True)
        for fund in template.funds
    ]


def validate_funds(funds: list[_FundSpec]) -> None:
    """PRD F2: 2 to 8 Pos Dana, and the percentages total exactly 100%."""
    if not MIN_FUNDS <= len(funds) <= MAX_FUNDS:
        raise InvalidInputError(
            f"Jumlah Pos Dana minimal {MIN_FUNDS} dan maksimal {MAX_FUNDS}. "
            f"Sekarang ada {len(funds)}."
        )
    keys = [fund.key for fund in funds]
    if len(set(keys)) != len(keys):
        raise InvalidInputError("Ada Pos Dana yang kodenya sama.")
    names = [fund.name.casefold() for fund in funds]
    if len(set(names)) != len(names):
        raise InvalidInputError("Ada Pos Dana yang namanya sama.")
    total = sum(fund.percent for fund in funds)
    if total != TOTAL_BASIS_POINTS:
        raise InvalidInputError(
            f"Total persentase harus tepat 100%. Sekarang {format_percent(total)}."
        )


def _matches_template(template: StrategyTemplate, funds: list[_FundSpec]) -> bool:
    return [(fund.key, fund.name, fund.percent) for fund in funds] == [
        (fund.key, fund.name, fund.percent) for fund in template.funds
    ]


def _effective_from(
    requested: date | None, current: AllocationStrategy | None, today: date
) -> date:
    this_month = today.replace(day=1)
    if requested is None:
        return this_month
    if requested.day != 1:
        raise InvalidInputError("Strategi mulai berlaku pada tanggal 1 di bulan yang dipilih.")
    if requested > this_month:
        raise InvalidInputError("Strategi belum bisa dijadwalkan untuk bulan yang akan datang.")
    if current is not None and requested < current.effective_from:
        raise InvalidInputError(
            "Strategi baru tidak boleh berlaku lebih awal dari strategi sebelumnya "
            f"({current.effective_from:%Y-%m}), supaya riwayat tidak berubah."
        )
    return requested


def _dropped_keys(session: Session, kept: set[str]) -> set[str]:
    used: set[str] = set(session.scalars(select(Fund.key).distinct()).all())
    used.update(
        key
        for key in session.scalars(select(Category.fund_key).distinct()).all()
        if key is not None
    )
    used.update(session.scalars(select(LifePlan.fund_key).distinct()).all())
    return used - kept


def _record_category_keys(session: Session, strategy: AllocationStrategy) -> None:
    """Keep the fund key of every expense category as it is under `strategy`.

    Called right before a newer version rewrites the categories. From then on a date
    inside `strategy` reads this record, not the category, so history stays put.
    """
    name = f"{CATMAP_PREFIX}{strategy.id}"
    if session.scalar(select(Setting.id).where(Setting.key == name)) is not None:
        return
    keys = {
        str(category_id): key
        for category_id, key in session.execute(
            select(Category.id, Category.fund_key).where(
                Category.kind == CategoryKind.EXPENSE, Category.fund_key.is_not(None)
            )
        ).all()
    }
    session.add(Setting(key=name, value=json.dumps(keys)))


def _followed(session: Session, new_id: int, old: str) -> str:
    """Where the earlier versions already sent the dropped key `old`.

    A key that left several versions ago was mapped to a fund of the version after it,
    which may be dropped in turn (`emas -> d`, then `d -> f`). The maps are followed in
    order, starting after the last version that still had the key.
    """
    strategies = session.execute(
        select(AllocationStrategy.id)
        .where(AllocationStrategy.id != new_id)
        .order_by(AllocationStrategy.effective_from, AllocationStrategy.id)
    ).all()
    order = [row.id for row in strategies]
    having = set(session.scalars(select(Fund.strategy_id).where(Fund.key == old)).all())
    last = max((position for position, sid in enumerate(order) if sid in having), default=-1)
    key = old
    for strategy_id in order[last + 1 :]:
        setting = session.scalar(
            select(Setting.value).where(Setting.key == f"{KEYMAP_PREFIX}{strategy_id}")
        )
        if setting is None:
            continue
        try:
            stored = json.loads(setting)
        except ValueError:
            continue
        if isinstance(stored, dict) and isinstance(stored.get(key), str):
            key = stored[key]
    return key


def save_strategy(session: Session, data: StrategyCreate, *, today: date) -> AllocationStrategy:
    """Validate and store a new strategy version, then apply it from its first month."""
    current = get_active_strategy(session)
    template_given = "template_key" in data.model_fields_set
    if template_given:
        template_key = data.template_key
    else:
        template_key = current.template_key if current is not None else None
    template = None
    if template_key:
        template = STRATEGY_TEMPLATES.get(template_key)
        if template is None:
            raise InvalidInputError("Template strategi tidak dikenal.")

    if data.funds is not None:
        funds = _from_inputs(data.funds, current)
    elif template is not None and template_given:
        funds = _from_template(template)
    else:
        raise InvalidInputError("Isi daftar Pos Dana, atau pilih salah satu template.")
    validate_funds(funds)

    new_keys = {fund.key for fund in funds}
    requested_map = data.category_fund_map or {}
    if any(target not in new_keys for target in requested_map.values()):
        raise InvalidInputError("Pemetaan Pos Dana menunjuk ke Pos Dana yang tidak ada.")
    effective_from = _effective_from(data.effective_from, current, today)

    if data.name:
        name = data.name
    elif template is not None:
        name = template.name
    elif current is not None and not template_given:
        name = current.name
    else:
        name = CUSTOM_NAME

    if current is not None:
        _record_category_keys(session, current)
    session.execute(update(AllocationStrategy).values(is_active=False))
    strategy = AllocationStrategy(
        name=name,
        template_key=template.key if template else None,
        effective_from=effective_from,
        is_active=True,
        is_modified=template is not None and not _matches_template(template, funds),
    )
    strategy.funds = [
        Fund(
            key=fund.key,
            name=fund.name,
            percent=fund.percent,
            color=fund.color,
            icon=fund.icon,
            sort_order=order,
            carry_over=fund.carry_over,
        )
        for order, fund in enumerate(funds)
    ]
    session.add(strategy)
    session.flush()

    # Funds that no longer exist hand over their categories, plans, and balance.
    keymap: dict[str, str] = {}
    for old in sorted(_dropped_keys(session, new_keys)):
        target = requested_map.get(old)
        if target is None:
            # Not named in the request: go where the earlier versions sent it first.
            followed = _followed(session, strategy.id, old)
            target = (
                followed
                if followed in new_keys
                else requested_map.get(followed) or resolve_fund(strategy, followed).key
            )
        keymap[old] = target
    session.add(Setting(key=f"{KEYMAP_PREFIX}{strategy.id}", value=json.dumps(keymap)))
    for old, new in keymap.items():
        session.execute(update(Category).where(Category.fund_key == old).values(fund_key=new))
        session.execute(update(LifePlan).where(LifePlan.fund_key == old).values(fund_key=new))
    session.flush()
    resync_from(session, effective_from, keymap)
    session.commit()
    # Categories and plans were changed in bulk: loaded objects must read again.
    session.expire_all()
    return get_active_strategy(session) or strategy


def reset_strategy(
    session: Session, *, today: date, effective_from: date | None = None
) -> AllocationStrategy:
    """Back to the original template of the current strategy (3 Warna Uang by default)."""
    current = get_active_strategy(session)
    template_key = current.template_key if current and current.template_key else None
    if template_key not in STRATEGY_TEMPLATES:
        template_key = DEFAULT_TEMPLATE_KEY
    return save_strategy(
        session,
        StrategyCreate(template_key=template_key, effective_from=effective_from),
        today=today,
    )
