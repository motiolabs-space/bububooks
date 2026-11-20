"""Category CRUD. Categories have two levels and expense categories map to a fund."""

from collections.abc import Sequence

from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.orm import Session

from bububook.models import Category, Rule, Transaction
from bububook.models.enums import CategoryKind
from bububook.schemas.categories import CategoryCreate, CategoryUpdate
from bububook.services.errors import ConflictError, InvalidInputError, NotFoundError
from bububook.services.ledger import restamp_expenses_from
from bububook.services.names import name_key
from bububook.services.seed import FALLBACK_CATEGORY_NAME, FALLBACK_INCOME_CATEGORY_NAME
from bububook.services.strategies import active_fund_keys, get_active_strategy

_FALLBACK_NAMES = {
    CategoryKind.EXPENSE: FALLBACK_CATEGORY_NAME.casefold(),
    CategoryKind.INCOME: FALLBACK_INCOME_CATEGORY_NAME.casefold(),
}
MSG_FALLBACK_STAYS = (
    "Kategori {name} tidak bisa dihapus: transaksi yang belum cocok dengan kategori lain "
    "ditampung di sini."
)


def list_categories(session: Session, kind: CategoryKind | None = None) -> Sequence[Category]:
    query = select(Category).order_by(Category.id)
    if kind is not None:
        query = query.where(Category.kind == kind)
    return session.scalars(query).all()


def get_category(session: Session, category_id: int) -> Category:
    category = session.get(Category, category_id)
    if category is None:
        raise NotFoundError("Kategori tidak ditemukan.")
    return category


def _count(
    session: Session, model: type[Category | Rule | Transaction], condition: ColumnElement[bool]
) -> int:
    return session.scalar(select(func.count()).select_from(model).where(condition)) or 0


def _has_children(session: Session, category_id: int) -> bool:
    return _count(session, Category, Category.parent_id == category_id) > 0


def _get_parent(session: Session, parent_id: int, kind: CategoryKind) -> Category:
    parent = session.get(Category, parent_id)
    if parent is None:
        raise InvalidInputError("Kategori induk tidak ditemukan.")
    if parent.parent_id is not None:
        raise InvalidInputError("Kategori hanya boleh dua tingkat.")
    if parent.kind != kind:
        raise InvalidInputError("Jenis kategori harus sama dengan kategori induknya.")
    return parent


def _check_name_is_free(
    session: Session, name: str, parent_id: int | None, kind: CategoryKind, own_id: int | None
) -> None:
    # The names are folded in Python, never in SQL: SQLite's lower() folds ASCII only
    # and PostgreSQL's folds by locale, so the same pair of names would be a duplicate
    # on one database and not on the other. Siblings are a handful of rows.
    query = select(Category.id, Category.name).where(Category.kind == kind)
    if parent_id is None:
        query = query.where(Category.parent_id.is_(None))
    else:
        query = query.where(Category.parent_id == parent_id)
    wanted = name_key(name)
    if any(
        name_key(sibling_name) == wanted
        for sibling_id, sibling_name in session.execute(query)
        if sibling_id != own_id
    ):
        raise ConflictError("Nama kategori ini sudah dipakai.")


def _resolve_fund_key(
    session: Session, kind: CategoryKind, fund_key: str | None, parent: Category | None
) -> str | None:
    """Expense categories must draw from a fund of the active strategy. Others have none."""
    if kind != CategoryKind.EXPENSE:
        if fund_key is not None:
            raise InvalidInputError("Hanya kategori pengeluaran yang terhubung ke Pos Dana.")
        return None
    if fund_key is None and parent is not None:
        fund_key = parent.fund_key
    if fund_key is None:
        raise InvalidInputError("Pilih Pos Dana untuk kategori pengeluaran ini.")
    if fund_key not in active_fund_keys(session):
        raise InvalidInputError("Pos Dana tidak ada di strategi alokasi yang aktif.")
    return fund_key


def create_category(session: Session, data: CategoryCreate) -> Category:
    parent = _get_parent(session, data.parent_id, data.kind) if data.parent_id else None
    _check_name_is_free(session, data.name, data.parent_id, data.kind, own_id=None)
    category = Category(
        name=data.name,
        parent_id=parent.id if parent else None,
        kind=data.kind,
        fund_key=_resolve_fund_key(session, data.kind, data.fund_key, parent),
        icon=data.icon if data.icon is not None else (parent.icon if parent else None),
        color=data.color if data.color is not None else (parent.color if parent else None),
    )
    session.add(category)
    session.commit()
    return category


def update_category(session: Session, category_id: int, data: CategoryUpdate) -> Category:
    category = get_category(session, category_id)
    changes = data.model_dump(exclude_unset=True)

    parent: Category | None = None
    if "parent_id" in changes:
        new_parent_id: int | None = changes["parent_id"]
        if new_parent_id is not None:
            if new_parent_id == category.id:
                raise InvalidInputError("Kategori tidak bisa menjadi induk dirinya sendiri.")
            if _has_children(session, category.id):
                raise InvalidInputError("Kategori hanya boleh dua tingkat.")
            parent = _get_parent(session, new_parent_id, category.kind)
        category.parent_id = new_parent_id
    elif category.parent_id is not None:
        parent = session.get(Category, category.parent_id)

    if "name" in changes:
        category.name = changes["name"]
    if "name" in changes or "parent_id" in changes:
        _check_name_is_free(
            session, category.name, category.parent_id, category.kind, own_id=category.id
        )
    if "fund_key" in changes:
        old_fund_key = category.fund_key
        category.fund_key = _resolve_fund_key(session, category.kind, changes["fund_key"], parent)
        if category.fund_key != old_fund_key:
            # Subcategories that followed the parent keep following it; one that was
            # given its own Pos Dana stays where it is.
            session.execute(
                update(Category)
                .where(Category.parent_id == category.id, Category.fund_key == old_fund_key)
                .values(fund_key=category.fund_key)
            )
            # Expenses recorded under the current strategy version move with the
            # category; earlier versions keep the fund they were recorded with.
            strategy = get_active_strategy(session)
            if strategy is not None:
                restamp_expenses_from(session, strategy.effective_from)
    if "icon" in changes:
        category.icon = changes["icon"]
    if "color" in changes:
        category.color = changes["color"]
    session.commit()
    return category


def is_fallback(session: Session, category: Category) -> bool:
    """True for the category that takes the rows nothing else matched.

    Categorization finds it by name: the first `Lainnya` among the expense categories
    and the first `Pemasukan Lainnya` among the income ones (`categorize.load_catalog`).
    """
    wanted = _FALLBACK_NAMES.get(category.kind)
    if wanted is None or category.name.casefold() != wanted:
        return False
    same_kind = select(Category.id, Category.name).where(Category.kind == category.kind)
    first = min(
        other_id for other_id, name in session.execute(same_kind) if name.casefold() == wanted
    )
    return first == category.id


def delete_category(session: Session, category_id: int) -> None:
    category = get_category(session, category_id)
    if is_fallback(session, category):
        # Without it, rows that match no rule would be left without any category.
        raise ConflictError(MSG_FALLBACK_STAYS.format(name=category.name))
    if _has_children(session, category_id):
        raise ConflictError("Kategori ini masih punya subkategori, jadi belum bisa dihapus.")
    if _count(session, Transaction, Transaction.category_id == category_id):
        raise ConflictError("Kategori ini masih dipakai transaksi, jadi belum bisa dihapus.")
    if _count(session, Rule, Rule.category_id == category_id):
        raise ConflictError("Kategori ini masih dipakai aturan, jadi belum bisa dihapus.")
    session.delete(category)
    session.commit()
