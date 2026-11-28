"""Allocation strategy lookups: the active version, and which version covers a date.

A strategy version covers the months from its `effective_from` up to the next version.
When two versions start in the same month the newer one (higher id) replaces the older.
Editing lives in `services/strategy_changes.py`.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from bububook.models import AllocationStrategy, Fund, Setting

# Where the fund keys that a new version dropped went: `strategy.keymap.<id>` in settings.
KEYMAP_PREFIX = "strategy.keymap."
# The fund key every expense category had while a version was the newest one:
# `strategy.catmap.<id>` in settings, written when the next version is saved. With it an
# old expense is always filed the way it was at the time (PRD F2 customization 4).
CATMAP_PREFIX = "strategy.catmap."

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
    # strategy id -> category id -> the fund key that category had under that version.
    catmaps: dict[int, dict[int, str]] = field(default_factory=dict)

    def index_at(self, when: date) -> int | None:
        if not self.versions:
            return None
        index = 0
        for position, version in enumerate(self.versions):
            if version.effective_from <= when:
                index = position
        # A date before the first version still uses the first version.
        return index

    def index_of(self, strategy_id: int) -> int | None:
        for position, version in enumerate(self.versions):
            if version.id == strategy_id:
                return position
        return None

    def at(self, when: date) -> AllocationStrategy | None:
        index = self.index_at(when)
        return None if index is None else self.versions[index]

    def keymap(self, strategy: AllocationStrategy) -> dict[str, str]:
        return self.keymaps.get(strategy.id, {})

    def fund_for(self, when: date, key: str | None) -> Fund | None:
        """The fund on a date, for a key that is meant as a key of that date."""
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

    def _step_forward(self, position: int, key: str) -> str:
        """`key` of version `position - 1`, as version `position` calls it."""
        version = self.versions[position]
        if not version.funds or any(fund.key == key for fund in version.funds):
            return key
        return resolve_fund(version, key, self.keymap(version)).key

    def _step_back(self, position: int, key: str) -> str:
        """`key` of version `position`, as version `position - 1` called it."""
        previous = self.versions[position - 1]
        if not previous.funds or any(fund.key == key for fund in previous.funds):
            return key
        funds = {fund.key: fund for fund in previous.funds}
        sources = [
            funds[old]
            for old, new in self.keymap(self.versions[position]).items()
            if new == key and old in funds
        ]
        if not sources:
            # Nothing was mapped to it: keep the key, an earlier version may know it.
            return key
        aliases = KEY_ALIASES.get(key, ())
        # Several funds were merged into this one: the fund with the same purpose first.
        return min(
            sources,
            key=lambda fund: (fund.key not in aliases, -fund.percent, fund.sort_order, fund.id),
        ).key

    def translate(self, key: str, source: int, target: int) -> str:
        """The fund key of version `target` that stands for `key` of version `source`.

        Forward (to a later version) it follows the map stored with each version in
        between; backward it follows those maps in reverse. Only the versions between
        the two are looked at, so a key that was dropped and came back later is never
        sent along the detour of the versions before `source`.
        """
        if not self.versions:
            return key
        if source < target:
            for position in range(source + 1, target + 1):
                key = self._step_forward(position, key)
        else:
            for position in range(source, target, -1):
                key = self._step_back(position, key)
        version = self.versions[target]
        if version.funds and all(fund.key != key for fund in version.funds):
            keymap = self.keymap(version) if source <= target else None
            key = resolve_fund(version, key, keymap).key
        return key

    def carry_target(self, source: int, target: int, key: str) -> str:
        """Where a balance kept under `key` in version `source` is in version `target`."""
        return self.translate(key, source, target)

    def current_key_at(self, index: int, key: str) -> str:
        """A key of the newest version (the fund of a plan), as version `index` called it."""
        return self.translate(key, len(self.versions) - 1, index)

    def category_key(
        self, index: int, category_id: int | None, current_key: str | None
    ) -> str | None:
        """The fund key an expense category has under version `index`.

        The newest version reads the category itself. An earlier version reads what was
        recorded for it when it was replaced; a category that is newer than that record
        is traced back through the key maps from the first version that knows it.
        None means that no fund is named, so the fallback fund takes it.
        """
        if current_key is None or category_id is None:
            return None
        key, source = current_key, len(self.versions) - 1
        for position in range(index, len(self.versions) - 1):
            recorded = self.catmaps.get(self.versions[position].id, {}).get(category_id)
            if recorded is not None:
                key, source = recorded, position
                break
        return self.translate(key, source, index)

    def expense_fund(
        self, index: int, category_id: int | None, current_key: str | None
    ) -> Fund | None:
        """The fund of version `index` that an expense in this category draws from."""
        strategy = self.versions[index]
        if not strategy.funds:
            return None
        key = self.category_key(index, category_id, current_key)
        keymap = self.keymap(strategy) if index == len(self.versions) - 1 else None
        return resolve_fund(strategy, key, keymap)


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
    catmaps: dict[int, dict[int, str]] = {}
    for setting in session.scalars(
        select(Setting).where(Setting.key.like(f"{CATMAP_PREFIX}%"))
    ).all():
        try:
            strategy_id = int(setting.key[len(CATMAP_PREFIX) :])
            loaded = json.loads(setting.value)
            if isinstance(loaded, dict):
                catmaps[strategy_id] = {int(category): str(key) for category, key in loaded.items()}
        except ValueError:
            continue
    return Timeline(versions=_in_force(strategies), keymaps=keymaps, catmaps=catmaps)


def first_version_id(session: Session) -> int | None:
    """The id of the version that has been there from the start, if there is one.

    It is the first entry of the timeline: the version that also answers for every date
    before its own `effective_from` (`Timeline.index_at`).
    """
    earliest = session.scalar(select(func.min(AllocationStrategy.effective_from)))
    if earliest is None:
        return None
    # Of several versions saved for the same month the last one is in force (`_in_force`).
    return session.scalar(
        select(func.max(AllocationStrategy.id)).where(AllocationStrategy.effective_from == earliest)
    )


def list_strategies(session: Session) -> Sequence[AllocationStrategy]:
    """Every saved version, newest first."""
    return session.scalars(
        select(AllocationStrategy)
        .options(selectinload(AllocationStrategy.funds))
        .order_by(AllocationStrategy.effective_from.desc(), AllocationStrategy.id.desc())
    ).all()
