"""Allocation strategy lookups: the active version, and which version covers a date.

A strategy version covers the months from its `effective_from` up to the next version.
When two versions start in the same month the newer one (higher id) replaces the older.
Editing lives in `services/strategy_changes.py`.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from bububook.models import AllocationStrategy, Fund, Setting

# Where the fund keys that a new version dropped went: `strategy.keymap.<id>` in settings.
KEYMAP_PREFIX = "strategy.keymap."

# The built-in templates use two sets of fund keys. When a key is missing from a
# strategy, the fund with the closest purpose (PRD F2) takes its place.
KEY_ALIASES: dict[str, tuple[str, ...]] = {
    "merah": ("harian",),
    "biru": ("simpanan",),
    "hijau": ("lain",),
    "emas": ("lain",),
    "harian": ("merah",),
    "simpanan": ("biru",),
    "lain": ("hijau",),
}


def get_active_strategy(session: Session) -> AllocationStrategy | None:
    """The newest strategy version (the one the editor shows), with its funds loaded."""
    return session.scalars(
        select(AllocationStrategy)
        .where(AllocationStrategy.is_active.is_(True))
        .options(selectinload(AllocationStrategy.funds))
        .order_by(AllocationStrategy.effective_from.desc(), AllocationStrategy.id.desc())
        .limit(1)
    ).first()


def active_fund_keys(session: Session) -> list[str]:
    strategy = get_active_strategy(session)
    return [fund.key for fund in strategy.funds] if strategy else []


def ordered_funds(strategy: AllocationStrategy) -> list[Fund]:
    """Funds in display order. The first one also receives the rounding remainder."""
    return sorted(strategy.funds, key=lambda fund: (fund.sort_order, fund.id))


def fallback_fund(strategy: AllocationStrategy) -> Fund:
    """Where money goes when nothing says which fund: the fund with the largest share."""
    return min(strategy.funds, key=lambda fund: (-fund.percent, fund.sort_order, fund.id))


def resolve_fund(
    strategy: AllocationStrategy, key: str | None, keymap: dict[str, str] | None = None
) -> Fund:
    """The fund of `strategy` that stands for `key`. Always returns a fund.

    Order: the key itself, the mapping recorded when the key was dropped, the fund with
    the closest purpose, then the fallback fund.
    """
    by_key = {fund.key: fund for fund in strategy.funds}
    if key is not None:
        if key in by_key:
            return by_key[key]
        mapped = (keymap or {}).get(key)
        if mapped is not None and mapped in by_key:
            return by_key[mapped]
        for alias in KEY_ALIASES.get(key, ()):
            if alias in by_key:
                return by_key[alias]
    return fallback_fund(strategy)


@dataclass(slots=True)
class Timeline:
    """Every strategy version that is in force for some month, oldest first."""

    versions: list[AllocationStrategy] = field(default_factory=list)
    keymaps: dict[int, dict[str, str]] = field(default_factory=dict)

    def index_at(self, when: date) -> int | None:
        if not self.versions:
            return None
        index = 0
        for position, version in enumerate(self.versions):
            if version.effective_from <= when:
                index = position
        # A date before the first version still uses the first version.
        return index

    def at(self, when: date) -> AllocationStrategy | None:
        index = self.index_at(when)
        return None if index is None else self.versions[index]

    def keymap(self, strategy: AllocationStrategy) -> dict[str, str]:
        return self.keymaps.get(strategy.id, {})

    def fund_for(self, when: date, key: str | None) -> Fund | None:
        strategy = self.at(when)
        if strategy is None or not strategy.funds:
            return None
        return resolve_fund(strategy, key, self.keymap(strategy))

    def intervals(self) -> list[tuple[date | None, date | None, AllocationStrategy]]:
        """(first day, first day after, version). None means no limit on that side."""
        result: list[tuple[date | None, date | None, AllocationStrategy]] = []
        for position, version in enumerate(self.versions):
            start = None if position == 0 else version.effective_from
            later = self.versions[position + 1 :]
            result.append((start, later[0].effective_from if later else None, version))
        return result

    def carry_target(self, index: int, key: str) -> str:
        """The fund key of version `index` that holds what was once kept under `key`."""
        seen = False
        for version in self.versions[: index + 1]:
            if any(fund.key == key for fund in version.funds):
                seen = True
            elif seen and version.funds:
                key = resolve_fund(version, key, self.keymap(version)).key
        target = self.versions[index]
        if target.funds and all(fund.key != key for fund in target.funds):
            key = resolve_fund(target, key, self.keymap(target)).key
        return key


def _in_force(strategies: Sequence[AllocationStrategy]) -> list[AllocationStrategy]:
    versions: list[AllocationStrategy] = []
    for strategy in strategies:  # ordered by effective_from, then id
        if versions and versions[-1].effective_from == strategy.effective_from:
            versions[-1] = strategy
        else:
            versions.append(strategy)
    return versions


def load_timeline(session: Session) -> Timeline:
    strategies = session.scalars(
        select(AllocationStrategy)
        .options(selectinload(AllocationStrategy.funds))
        .order_by(AllocationStrategy.effective_from, AllocationStrategy.id)
    ).all()
    keymaps: dict[int, dict[str, str]] = {}
    for setting in session.scalars(
        select(Setting).where(Setting.key.like(f"{KEYMAP_PREFIX}%"))
    ).all():
        try:
            strategy_id = int(setting.key[len(KEYMAP_PREFIX) :])
            loaded = json.loads(setting.value)
        except ValueError:
            continue
        if isinstance(loaded, dict):
            keymaps[strategy_id] = {str(old): str(new) for old, new in loaded.items()}
    return Timeline(versions=_in_force(strategies), keymaps=keymaps)


def list_strategies(session: Session) -> Sequence[AllocationStrategy]:
    """Every saved version, newest first."""
    return session.scalars(
        select(AllocationStrategy)
        .options(selectinload(AllocationStrategy.funds))
        .order_by(AllocationStrategy.effective_from.desc(), AllocationStrategy.id.desc())
    ).all()
