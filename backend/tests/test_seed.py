"""First-run seed: default strategy, funds, and categories."""

from collections import Counter

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from bububook.core.db import make_engine, make_session_factory, sqlite_url
from bububook.core.settings import Settings
from bububook.main import create_app
from bububook.models import AllocationStrategy, Category, Fund, Setting
from bububook.models.enums import CategoryKind
from bububook.services.fallbacks import (
    FALLBACK_CATEGORY_NAME,
    KEY_FALLBACK_EXPENSE,
    KEY_FALLBACK_INCOME,
    fallback_ids,
)
from bububook.services.seed import seed_database
from bububook.services.strategies import active_fund_keys, get_active_strategy
from bububook.services.strategy_templates import (
    DEFAULT_TEMPLATE_KEY,
    STRATEGY_TEMPLATES,
    TOTAL_BASIS_POINTS,
)
from tests.local_client import local_client


def _count(session: Session, model: type[AllocationStrategy] | type[Category] | type[Fund]) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_seeds_three_warna_uang_as_the_active_strategy(session: Session) -> None:
    result = seed_database(session)
    assert result.strategy_created is True

    strategy = get_active_strategy(session)
    assert strategy is not None
    assert strategy.template_key == "tiga_warna_uang"
    assert strategy.name == "3 Warna Uang"
    assert strategy.is_active is True
    assert strategy.is_modified is False
    assert strategy.effective_from.day == 1
    assert _count(session, AllocationStrategy) == 1

    # Emas is set aside first, then Merah, Biru, Hijau.
    assert [(fund.key, fund.name, fund.percent) for fund in strategy.funds] == [
        ("emas", "Uang Emas", 1000),
        ("merah", "Uang Merah", 6000),
        ("biru", "Uang Biru", 2000),
        ("hijau", "Uang Hijau", 1000),
    ]
    assert [fund.sort_order for fund in strategy.funds] == [0, 1, 2, 3]
    assert sum(fund.percent for fund in strategy.funds) == TOTAL_BASIS_POINTS
    assert all(fund.carry_over for fund in strategy.funds)
    assert {fund.key: fund.color for fund in strategy.funds} == {
        "emas": "#e7b54e",
        "merah": "#da7b70",
        "biru": "#79afc4",
        "hijau": "#4b9f70",
    }


def test_every_template_totals_exactly_100_percent() -> None:
    assert set(STRATEGY_TEMPLATES) == {
        "tiga_warna_uang",
        "sederhana",
        "kejar_tabungan",
        "lunasi_utang",
    }
    assert DEFAULT_TEMPLATE_KEY in STRATEGY_TEMPLATES
    for template in STRATEGY_TEMPLATES.values():
        assert sum(fund.percent for fund in template.funds) == TOTAL_BASIS_POINTS, template.key
        keys = [fund.key for fund in template.funds]
        assert len(keys) == len(set(keys)), template.key
        assert 2 <= len(keys) <= 8, template.key
    assert [fund.percent for fund in STRATEGY_TEMPLATES["sederhana"].funds] == [6000, 2000, 2000]
    assert [fund.percent for fund in STRATEGY_TEMPLATES["kejar_tabungan"].funds] == [
        5000,
        4000,
        1000,
    ]
    assert [fund.percent for fund in STRATEGY_TEMPLATES["lunasi_utang"].funds] == [
        7000,
        1000,
        2000,
    ]


def test_seeds_categories_of_every_kind(session: Session) -> None:
    result = seed_database(session)
    categories = session.scalars(select(Category)).all()
    assert result.categories_created == len(categories) > 0
    kinds = Counter(category.kind for category in categories)
    assert kinds[CategoryKind.EXPENSE] > 0
    assert kinds[CategoryKind.INCOME] > 0
    assert kinds[CategoryKind.TRANSFER] > 0
    assert all(category.name.strip() and category.icon for category in categories)


def test_seeded_expense_categories_map_to_a_fund_of_the_strategy(session: Session) -> None:
    seed_database(session)
    fund_keys = set(active_fund_keys(session))
    assert fund_keys == {"emas", "merah", "biru", "hijau"}
    used: set[str] = set()
    for category in session.scalars(select(Category)).all():
        if category.kind == CategoryKind.EXPENSE:
            assert category.fund_key in fund_keys, category.name
            used.add(category.fund_key)
        else:
            assert category.fund_key is None, category.name
    # Every Pos Dana has at least one category that draws from it.
    assert used == fund_keys


# PRD F2, 3 Warna Uang: Merah is daily living, Biru is growth (investment, education),
# Hijau is protection (emergency fund, insurance), Emas is giving.
FUND_PURPOSES = {
    "Makanan & Minuman": "merah",
    "Transportasi": "merah",
    "Tagihan": "merah",
    "Cicilan & Utang": "merah",
    "Belanja": "merah",
    "Kesehatan": "merah",
    "Hiburan": "merah",
    "Keluarga": "merah",
    "Lainnya": "merah",
    "Investasi & Tabungan": "biru",
    "Pendidikan": "biru",
    "Dana Darurat": "hijau",
    "Asuransi": "hijau",
    "Zakat, Infaq, Sedekah": "emas",
}


def test_seeded_categories_follow_the_fund_purposes_of_the_prd(session: Session) -> None:
    seed_database(session)
    categories = session.scalars(select(Category)).all()
    top_level = {
        category.name: category.fund_key
        for category in categories
        if category.kind == CategoryKind.EXPENSE and category.parent_id is None
    }
    assert top_level == FUND_PURPOSES
    by_id = {category.id: category for category in categories}
    for name, fund_key in (("Zakat", "emas"), ("Infaq", "emas"), ("Asuransi Jiwa", "hijau")):
        child = next(category for category in categories if category.name == name)
        assert child.fund_key == fund_key, name
        assert child.parent_id is not None
        assert by_id[child.parent_id].fund_key == fund_key


def test_seeded_categories_have_two_levels_only(session: Session) -> None:
    seed_database(session)
    categories = {category.id: category for category in session.scalars(select(Category)).all()}
    children = [category for category in categories.values() if category.parent_id is not None]
    assert children
    for child in children:
        parent = categories[child.parent_id]  # type: ignore[index]
        assert parent.parent_id is None, child.name
        assert parent.kind == child.kind, child.name
        assert parent.fund_key == child.fund_key, child.name


def test_seeded_sibling_names_are_unique(session: Session) -> None:
    seed_database(session)
    names = Counter(
        (category.kind, category.parent_id, category.name.lower())
        for category in session.scalars(select(Category)).all()
    )
    assert [key for key, count in names.items() if count > 1] == []


def test_fallback_category_exists(session: Session) -> None:
    seed_database(session)
    fallback = session.scalars(
        select(Category).where(Category.name == FALLBACK_CATEGORY_NAME)
    ).one()
    assert fallback.kind == CategoryKind.EXPENSE
    assert fallback.parent_id is None


def test_seed_is_idempotent(session: Session) -> None:
    seed_database(session)
    before = (_count(session, AllocationStrategy), _count(session, Fund), _count(session, Category))
    again = seed_database(session)
    assert again.strategy_created is False
    assert again.categories_created == 0
    after = (_count(session, AllocationStrategy), _count(session, Fund), _count(session, Category))
    assert after == before
    assert before[1] == 4


def test_deleted_seed_rows_do_not_come_back_except_the_fallbacks(session: Session) -> None:
    seed_database(session)
    session.execute(delete(Category).where(Category.parent_id.is_not(None)))
    session.execute(delete(Category))
    session.commit()
    again = seed_database(session)
    assert again.categories_created == 0
    # E2E round 2, C1: a book is never left without the two fallback categories.
    assert again.fallbacks_restored == 2
    assert _fallback_names(session) == {
        CategoryKind.EXPENSE: "Lainnya",
        CategoryKind.INCOME: "Pemasukan Lainnya",
    }
    assert _count(session, Category) == 2
    assert seed_database(session).fallbacks_restored == 0


def test_existing_data_is_never_overwritten(session: Session) -> None:
    session.add(Category(name="Punyaku", kind=CategoryKind.INCOME))
    session.commit()
    result = seed_database(session)
    assert result.categories_created == 0
    assert result.strategy_created is True
    names = [category.name for category in session.scalars(select(Category)).all()]
    assert sorted(names) == ["Lainnya", "Pemasukan Lainnya", "Punyaku"]


def _fallback_names(session: Session) -> dict[CategoryKind, str]:
    return {
        kind: session.get_one(Category, category_id).name
        for kind, category_id in fallback_ids(session).items()
    }


def test_the_seed_records_the_fallback_categories_by_id(session: Session) -> None:
    result = seed_database(session)
    assert result.fallbacks_restored == 0
    assert _fallback_names(session) == {
        CategoryKind.EXPENSE: "Lainnya",
        CategoryKind.INCOME: "Pemasukan Lainnya",
    }


def test_a_book_from_before_the_ids_were_recorded_finds_its_fallbacks(session: Session) -> None:
    """An upgraded book: seeded long ago, no `category.fallback.*` settings yet."""
    seed_database(session)
    session.execute(
        delete(Setting).where(Setting.key.in_([KEY_FALLBACK_EXPENSE, KEY_FALLBACK_INCOME]))
    )
    session.commit()
    before = _count(session, Category)
    assert seed_database(session).fallbacks_restored == 0
    assert _count(session, Category) == before
    assert set(_fallback_names(session).values()) == {"Lainnya", "Pemasukan Lainnya"}


def test_a_book_whose_fallback_was_renamed_before_gets_a_new_one(session: Session) -> None:
    """Before the ids were recorded a renamed fallback stopped being the fallback."""
    seed_database(session)
    session.execute(
        delete(Setting).where(Setting.key.in_([KEY_FALLBACK_EXPENSE, KEY_FALLBACK_INCOME]))
    )
    old = session.scalars(select(Category).where(Category.name == "Lainnya")).one()
    old.name = "Serba-serbi"
    session.commit()
    assert seed_database(session).fallbacks_restored == 1
    new_id = fallback_ids(session)[CategoryKind.EXPENSE]
    assert new_id != old.id
    made = session.get_one(Category, new_id)
    assert (made.name, made.parent_id, made.fund_key) == ("Lainnya", None, "merah")


def test_a_recorded_id_of_the_wrong_kind_is_not_trusted(session: Session) -> None:
    seed_database(session)
    gaji = session.scalars(select(Category).where(Category.name == "Gaji")).one()
    setting = session.scalars(select(Setting).where(Setting.key == KEY_FALLBACK_EXPENSE)).one()
    setting.value = str(gaji.id)
    session.commit()
    assert CategoryKind.EXPENSE not in fallback_ids(session)
    seed_database(session)
    assert _fallback_names(session)[CategoryKind.EXPENSE] == "Lainnya"


def test_app_start_migrates_and_seeds_once(settings: Settings) -> None:
    for _ in range(2):  # the second start must not seed again
        with local_client(create_app(settings)) as client:
            assert client.get("/api/health").status_code == 200
    assert settings.db_path.is_file()

    engine = make_engine(sqlite_url(settings.db_path))
    try:
        with make_session_factory(engine)() as session:
            assert _count(session, AllocationStrategy) == 1
            assert _count(session, Fund) == 4
            names = [category.name for category in session.scalars(select(Category)).all()]
            assert names.count(FALLBACK_CATEGORY_NAME) == 1
            assert names.count("Gaji") == 1
    finally:
        engine.dispose()
