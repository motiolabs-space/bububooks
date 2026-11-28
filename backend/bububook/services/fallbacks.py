"""The two fallback categories: where a row goes that no rule, keyword, or AI matched.

One takes money out (`Lainnya` when seeded), one takes money in (`Pemasukan Lainnya`):
an expense category on an income would draw from a Pos Dana. They are recognised by
their id, kept in the `settings` table, never by their name: the user may rename them,
and they stay the fallback. They cannot be deleted (`services/categories.py`), and
`ensure_fallback_categories` runs at every start, so a book is never left without them:
a book whose fallback was removed before this rule existed gets it back.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from bububook.models import AllocationStrategy, Category, Setting
from bububook.models.enums import CategoryKind
from bububook.services.names import name_key
from bububook.services.strategies import fallback_fund, get_active_strategy

# Seeded names (build spec 7.2). Only used to find the category once, and to make it anew.
FALLBACK_CATEGORY_NAME = "Lainnya"
FALLBACK_INCOME_CATEGORY_NAME = "Pemasukan Lainnya"

KEY_FALLBACK_EXPENSE = "category.fallback.expense"
KEY_FALLBACK_INCOME = "category.fallback.income"

SEED_FUND_KEY = "merah"
MUTED = "#758179"

# kind -> (setting key, seeded name, icon)
_FALLBACKS: dict[CategoryKind, tuple[str, str, str]] = {
    CategoryKind.EXPENSE: (KEY_FALLBACK_EXPENSE, FALLBACK_CATEGORY_NAME, "📦"),
    CategoryKind.INCOME: (KEY_FALLBACK_INCOME, FALLBACK_INCOME_CATEGORY_NAME, "💰"),
}


def _stored_id(session: Session, key: str) -> int | None:
    value = session.scalar(select(Setting.value).where(Setting.key == key))
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def fallback_ids(session: Session) -> dict[CategoryKind, int]:
    """The id of the fallback category per kind. A kind is missing only before the seed."""
    result: dict[CategoryKind, int] = {}
    for kind, (key, _, _) in _FALLBACKS.items():
        category_id = _stored_id(session, key)
        if category_id is None:
            continue
        # The stored id must still be a category of the right direction of money.
        if session.scalar(select(Category.kind).where(Category.id == category_id)) == kind:
            result[kind] = category_id
    return result


def is_fallback(session: Session, category: Category) -> bool:
    """True for the category that takes the rows nothing else matched."""
    return fallback_ids(session).get(category.kind) == category.id


def _fund_key_for_new(session: Session) -> str:
    strategy: AllocationStrategy | None = get_active_strategy(session)
    if strategy is None or not strategy.funds:
        return SEED_FUND_KEY
    if any(fund.key == SEED_FUND_KEY for fund in strategy.funds):
        return SEED_FUND_KEY
    return fallback_fund(strategy).key


def ensure_fallback_categories(session: Session) -> int:
    """Make sure both fallback categories exist and are recorded. Returns how many were made.

    Order per kind: the recorded id when it still names a category of that kind; else
    the first category of that kind that carries the seeded name (how the fallback was
    found before ids were recorded); else a new category with the seeded name. Does
    not commit.
    """
    known = fallback_ids(session)
    created = 0
    for kind, (key, name, icon) in _FALLBACKS.items():
        if kind in known:
            continue
        wanted = name_key(name)
        category_id = next(
            (
                found_id
                for found_id, found_name in session.execute(
                    select(Category.id, Category.name)
                    .where(Category.kind == kind)
                    .order_by(Category.id)
                )
                if name_key(found_name) == wanted
            ),
            None,
        )
        if category_id is None:
            category = Category(
                name=name,
                kind=kind,
                fund_key=_fund_key_for_new(session) if kind == CategoryKind.EXPENSE else None,
                icon=icon,
                color=MUTED,
            )
            session.add(category)
            session.flush()
            category_id = category.id
            created += 1
        setting = session.scalars(select(Setting).where(Setting.key == key)).first()
        if setting is None:
            session.add(Setting(key=key, value=str(category_id)))
        else:
            setting.value = str(category_id)
    session.flush()
    return created
