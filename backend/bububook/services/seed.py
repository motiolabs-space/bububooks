"""First-run seed: default allocation strategy with its funds, and default categories.

Each part is seeded once. A flag in `settings` records that it happened, so a user
who later renames or deletes seeded rows never gets them back on restart. The one
exception is the two fallback categories (`services/fallbacks.py`): categorization
needs them, so every start makes sure they are there.
"""

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from bububook.models import AllocationStrategy, Category, Fund, Setting
from bububook.models.enums import CategoryKind
from bububook.services.fallbacks import (
    FALLBACK_CATEGORY_NAME,
    FALLBACK_INCOME_CATEGORY_NAME,
    MUTED,
    ensure_fallback_categories,
)
from bububook.services.strategy_templates import (
    BLUE,
    CORAL,
    DEFAULT_TEMPLATE_KEY,
    GOLD,
    GREEN,
    STRATEGY_TEMPLATES,
)

SEED_STRATEGY_FLAG = "seed.strategy"
SEED_CATEGORIES_FLAG = "seed.categories"

# The seeded strategy applies to every transaction date, including old imported ones.
SEED_EFFECTIVE_FROM = date(2000, 1, 1)

FUND_COLORS = {"merah": CORAL, "biru": BLUE, "hijau": GREEN, "emas": GOLD}


@dataclass(frozen=True)
class CategorySeed:
    name: str
    icon: str
    fund_key: str | None = None
    children: tuple[str, ...] = field(default=())


# Fund mapping follows the purpose of each Pos Dana in PRD F2.
EXPENSE_CATEGORIES: tuple[CategorySeed, ...] = (
    CategorySeed(
        "Makanan & Minuman", "🍚", "merah", ("Belanja Dapur", "Makan di Luar", "Jajan & Kopi")
    ),
    CategorySeed(
        "Transportasi",
        "🛵",
        "merah",
        ("Bensin", "Transportasi Online", "Angkutan Umum", "Parkir & Tol"),
    ),
    CategorySeed(
        "Tagihan",
        "💡",
        "merah",
        ("Listrik", "Air", "Internet & Pulsa", "Sewa Tempat Tinggal"),
    ),
    CategorySeed("Cicilan & Utang", "💳", "merah", ("Cicilan", "Kartu Kredit")),
    CategorySeed("Belanja", "🛍️", "merah", ("Pakaian", "Kebutuhan Rumah", "Belanja Online")),
    CategorySeed("Kesehatan", "🩺", "merah", ("Dokter & Obat",)),
    CategorySeed("Hiburan", "🎬", "merah", ("Langganan", "Rekreasi")),
    CategorySeed("Keluarga", "👪", "merah", ("Anak", "Orang Tua")),
    CategorySeed(FALLBACK_CATEGORY_NAME, "📦", "merah"),
    CategorySeed("Investasi & Tabungan", "📈", "biru", ("Investasi", "Deposito", "Dana Pensiun")),
    CategorySeed("Pendidikan", "🎓", "biru", ("Sekolah & Kuliah", "Kursus & Buku")),
    CategorySeed("Dana Darurat", "🛟", "hijau"),
    CategorySeed("Asuransi", "🛡️", "hijau", ("Asuransi Kesehatan", "Asuransi Jiwa")),
    CategorySeed("Zakat, Infaq, Sedekah", "🤲", "emas", ("Zakat", "Infaq", "Sedekah")),
)

INCOME_CATEGORIES: tuple[CategorySeed, ...] = (
    CategorySeed("Gaji", "💼"),
    CategorySeed("Bonus & THR", "🎁"),
    CategorySeed("Usaha", "🏪"),
    CategorySeed("Penghasilan Tambahan", "✨"),
    CategorySeed(FALLBACK_INCOME_CATEGORY_NAME, "💰"),
)

TRANSFER_CATEGORIES: tuple[CategorySeed, ...] = (
    CategorySeed("Transfer Antar Rekening", "🔁"),
    CategorySeed("Isi Saldo Dompet Digital", "📲"),
    CategorySeed("Tarik Tunai", "🏧"),
)


@dataclass(frozen=True)
class SeedResult:
    strategy_created: bool
    categories_created: int
    # Fallback categories that had gone missing and were made again (0 on a fresh seed).
    fallbacks_restored: int = 0


def _flag_is_set(session: Session, key: str) -> bool:
    return session.scalar(select(Setting.id).where(Setting.key == key)) is not None


def _set_flag(session: Session, key: str) -> None:
    session.add(Setting(key=key, value="1"))


def _is_empty(session: Session, model: type[AllocationStrategy] | type[Category]) -> bool:
    return (session.scalar(select(func.count()).select_from(model)) or 0) == 0


def seed_default_strategy(session: Session) -> bool:
    """Create the 3 Warna Uang strategy and its funds. Returns True when rows were added."""
    if _flag_is_set(session, SEED_STRATEGY_FLAG):
        return False
    created = False
    if _is_empty(session, AllocationStrategy):
        template = STRATEGY_TEMPLATES[DEFAULT_TEMPLATE_KEY]
        strategy = AllocationStrategy(
            name=template.name,
            template_key=template.key,
            effective_from=SEED_EFFECTIVE_FROM,
            is_active=True,
            is_modified=False,
        )
        strategy.funds = [
            Fund(
                key=fund.key,
                name=fund.name,
                percent=fund.percent,
                color=fund.color,
                icon=fund.icon,
                sort_order=order,
                carry_over=True,
            )
            for order, fund in enumerate(template.funds)
        ]
        session.add(strategy)
        created = True
    _set_flag(session, SEED_STRATEGY_FLAG)
    return created


def _add_categories(session: Session, kind: CategoryKind, seeds: tuple[CategorySeed, ...]) -> int:
    count = 0
    for seed in seeds:
        color = FUND_COLORS.get(seed.fund_key, MUTED) if seed.fund_key else MUTED
        parent = Category(
            name=seed.name, kind=kind, fund_key=seed.fund_key, icon=seed.icon, color=color
        )
        session.add(parent)
        session.flush()  # the children need the parent id
        count += 1
        for child_name in seed.children:
            session.add(
                Category(
                    name=child_name,
                    parent_id=parent.id,
                    kind=kind,
                    fund_key=seed.fund_key,
                    icon=seed.icon,
                    color=color,
                )
            )
            count += 1
    return count


def seed_default_categories(session: Session) -> int:
    """Create the default two-level categories. Returns the number of rows added."""
    if _flag_is_set(session, SEED_CATEGORIES_FLAG):
        return 0
    count = 0
    if _is_empty(session, Category):
        count += _add_categories(session, CategoryKind.EXPENSE, EXPENSE_CATEGORIES)
        count += _add_categories(session, CategoryKind.INCOME, INCOME_CATEGORIES)
        count += _add_categories(session, CategoryKind.TRANSFER, TRANSFER_CATEGORIES)
    _set_flag(session, SEED_CATEGORIES_FLAG)
    return count


def seed_database(session: Session) -> SeedResult:
    """Seed everything a fresh database needs. Idempotent. Commits."""
    strategy_created = seed_default_strategy(session)
    categories_created = seed_default_categories(session)
    session.flush()
    fallbacks_restored = ensure_fallback_categories(session)
    session.commit()
    return SeedResult(
        strategy_created=strategy_created,
        categories_created=categories_created,
        fallbacks_restored=fallbacks_restored,
    )
