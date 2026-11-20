"""SQLAlchemy models. See docs/BUBUBOOK_BUILD.md section 6.

Money is integer rupiah (BigInteger: totals pass the 32-bit limit quickly).
Percentages are integer basis points (6000 = 60%).
"""

from datetime import date
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bububook.core.db import Base
from bububook.models.enums import (
    AccountType,
    Cadence,
    CategorizedBy,
    CategoryKind,
    CheckinKind,
    ImportStatus,
    LifePlanStatus,
    Mood,
    ReminderKind,
    Scope,
    TransactionType,
    enum_column,
)

DEFAULT_CURRENCY = "IDR"


class Account(Base):
    __tablename__ = "accounts"

    name: Mapped[str] = mapped_column(String(120))
    type: Mapped[AccountType] = mapped_column(enum_column(AccountType))
    institution: Mapped[str | None] = mapped_column(String(120))
    # Only the masked form is ever stored (last 4 digits visible).
    masked_number: Mapped[str | None] = mapped_column(String(40))
    currency: Mapped[str] = mapped_column(String(3), default=DEFAULT_CURRENCY)


class ImportFile(Base):
    __tablename__ = "import_files"

    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    source_type: Mapped[str] = mapped_column(String(60))
    status: Mapped[ImportStatus] = mapped_column(
        enum_column(ImportStatus), default=ImportStatus.PENDING
    )
    error: Mapped[str | None] = mapped_column(Text)
    # Transactions added by this file. Rows that already existed are in duplicate_count.
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0)
    # The account the rows belong to, when the user named one.
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), index=True)
    # File name inside data/pending, data/processed, or data/failed (the status says which).
    stored_name: Mapped[str | None] = mapped_column(String(255))
    # Generic CSV/XLSX only: {"mapping": {...}, "confidence": 0.0-1.0, "signature": str | None}.
    # While status is pending this is the proposal the user still has to confirm.
    mapping: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    # True when the rows came from a guess that the user should check (AI-read PDF).
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)


class Category(Base):
    __tablename__ = "categories"

    name: Mapped[str] = mapped_column(String(80))
    # Two levels only: a parent has no parent itself (enforced in the service layer).
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), index=True)
    kind: Mapped[CategoryKind] = mapped_column(enum_column(CategoryKind))
    # Which fund (Pos Dana) an expense in this category draws from. Null for income and transfer.
    fund_key: Mapped[str | None] = mapped_column(String(40))
    icon: Mapped[str | None] = mapped_column(String(16))
    color: Mapped[str | None] = mapped_column(String(9))


class AllocationStrategy(Base):
    """One version of the allocation strategy. A new row is created on every change."""

    __tablename__ = "allocation_strategies"

    name: Mapped[str] = mapped_column(String(80))
    # Null for a fully custom ("Bebas") strategy.
    template_key: Mapped[str | None] = mapped_column(String(40))
    # Always the first day of a month.
    effective_from: Mapped[date] = mapped_column(Date, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_modified: Mapped[bool] = mapped_column(Boolean, default=False)

    funds: Mapped[list["Fund"]] = relationship(
        back_populates="strategy",
        cascade="all, delete-orphan",
        order_by="Fund.sort_order",
    )


class Fund(Base):
    """Pos Dana. `key` is stable across strategy versions."""

    __tablename__ = "funds"
    __table_args__ = (
        UniqueConstraint("strategy_id", "key"),
        # Basis points of one Pos Dana. The 100% total of a strategy is a service rule.
        CheckConstraint("percent >= 0 AND percent <= 10000", name="percent_range"),
    )

    strategy_id: Mapped[int] = mapped_column(
        ForeignKey("allocation_strategies.id", ondelete="CASCADE"), index=True
    )
    key: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(80))
    percent: Mapped[int] = mapped_column(Integer)  # basis points
    color: Mapped[str | None] = mapped_column(String(9))
    icon: Mapped[str | None] = mapped_column(String(16))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    carry_over: Mapped[bool] = mapped_column(Boolean, default=True)

    strategy: Mapped[AllocationStrategy] = relationship(back_populates="funds")


class LifePlan(Base):
    __tablename__ = "life_plans"

    name: Mapped[str] = mapped_column(String(120))
    target_amount: Mapped[int] = mapped_column(BigInteger)
    target_date: Mapped[date] = mapped_column(Date)
    saved_amount: Mapped[int] = mapped_column(BigInteger, default=0)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[LifePlanStatus] = mapped_column(
        enum_column(LifePlanStatus), default=LifePlanStatus.ACTIVE
    )
    fund_key: Mapped[str] = mapped_column(String(40))


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_date_type", "date", "type"),
        Index("ix_transactions_fund_id_date", "fund_id", "date"),
        # Month totals per type and the incomes of a month (dashboard, ledger).
        Index("ix_transactions_type_date", "type", "date"),
        # Darurat rows of a date range (mood engine): a few rows instead of the history.
        Index("ix_transactions_is_emergency_date", "is_emergency", "date"),
    )

    # Null for a manual record that is not tied to an account.
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), index=True)
    import_file_id: Mapped[int | None] = mapped_column(ForeignKey("import_files.id"), index=True)
    date: Mapped[date] = mapped_column(Date)
    type: Mapped[TransactionType] = mapped_column(enum_column(TransactionType))
    fund_id: Mapped[int | None] = mapped_column(ForeignKey("funds.id"))
    life_plan_id: Mapped[int | None] = mapped_column(ForeignKey("life_plans.id"), index=True)
    # Signed integer rupiah: negative = money out.
    amount: Mapped[int] = mapped_column(BigInteger)
    description: Mapped[str] = mapped_column(String(500), default="")
    merchant: Mapped[str | None] = mapped_column(String(160))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), index=True)
    scope: Mapped[Scope] = mapped_column(enum_column(Scope), default=Scope.PRIBADI)
    # True once the user picked the scope by hand: rules and AI then leave it alone.
    scope_set_by_user: Mapped[bool] = mapped_column(Boolean, default=False)
    is_emergency: Mapped[bool] = mapped_column(Boolean, default=False)
    categorized_by: Mapped[CategorizedBy | None] = mapped_column(enum_column(CategorizedBy))
    confidence: Mapped[float | None] = mapped_column(Float)
    dedup_hash: Mapped[str] = mapped_column(String(64), unique=True)


class Rule(Base):
    __tablename__ = "rules"

    # A substring of the description, or a regular expression when is_regex is true.
    pattern: Mapped[str] = mapped_column(String(255))
    is_regex: Mapped[bool] = mapped_column(Boolean, default=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    scope: Mapped[Scope | None] = mapped_column(enum_column(Scope))
    priority: Mapped[int] = mapped_column(Integer, default=0)


class IncomeAllocation(Base):
    """One row per fund per income transaction."""

    __tablename__ = "income_allocations"
    __table_args__ = (UniqueConstraint("transaction_id", "fund_key"),)

    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), index=True
    )
    fund_key: Mapped[str] = mapped_column(String(40), index=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    is_override: Mapped[bool] = mapped_column(Boolean, default=False)


class DailyCheckin(Base):
    __tablename__ = "daily_checkins"

    date: Mapped[date] = mapped_column(Date, unique=True)
    kind: Mapped[CheckinKind] = mapped_column(enum_column(CheckinKind))


class IncomeReminder(Base):
    __tablename__ = "income_reminders"

    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[ReminderKind] = mapped_column(enum_column(ReminderKind), default=ReminderKind.MAIN)
    cadence: Mapped[Cadence] = mapped_column(enum_column(Cadence))
    expected_amount: Mapped[int] = mapped_column(BigInteger)
    next_due: Mapped[date] = mapped_column(Date, index=True)


class MoodSnapshot(Base):
    __tablename__ = "mood_snapshots"
    __table_args__ = (
        CheckConstraint("kenyang >= 0 AND kenyang <= 100", name="kenyang_range"),
        CheckConstraint("disiplin >= 0 AND disiplin <= 100", name="disiplin_range"),
    )

    date: Mapped[date] = mapped_column(Date, index=True)
    mood: Mapped[Mood] = mapped_column(enum_column(Mood))
    kenyang: Mapped[int] = mapped_column(Integer)  # 0 to 100
    disiplin: Mapped[int] = mapped_column(Integer)  # 0 to 100
    streak: Mapped[int] = mapped_column(Integer, default=0)
    reasons: Mapped[list[Any]] = mapped_column(JSON, default=list)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(80), unique=True)
    value: Mapped[str] = mapped_column(Text, default="")
