"""Enumerations stored as plain strings (portable between SQLite and PostgreSQL)."""

from enum import StrEnum
from typing import Any

from sqlalchemy import Enum as SAEnum


class AccountType(StrEnum):
    BANK = "bank"
    CREDIT_CARD = "credit_card"
    EWALLET = "ewallet"
    MARKETPLACE = "marketplace"
    CASH = "cash"


class ImportStatus(StrEnum):
    PENDING = "pending"
    PROCESSED = "processed"
    FAILED = "failed"


class TransactionType(StrEnum):
    PEMASUKAN = "pemasukan"
    PENGELUARAN = "pengeluaran"
    SETORAN = "setoran"
    TRANSFER = "transfer"


class Scope(StrEnum):
    BISNIS = "bisnis"
    PRIBADI = "pribadi"
    KELUARGA = "keluarga"


class CategorizedBy(StrEnum):
    RULE = "rule"
    AI = "ai"
    USER = "user"


class CategoryKind(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"


class CheckinKind(StrEnum):
    RECORDED = "recorded"
    NO_TRANSACTION_TODAY = "no_transaction_today"


class LifePlanStatus(StrEnum):
    ACTIVE = "active"
    ACHIEVED = "achieved"
    ARCHIVED = "archived"


class ReminderKind(StrEnum):
    MAIN = "main"
    SECOND_INCOME = "second_income"


class Cadence(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"


class Mood(StrEnum):
    SENANG = "senang"
    SEDIH = "sedih"
    MARAH = "marah"


def enum_column(enum_cls: type[StrEnum]) -> SAEnum:
    """A VARCHAR column that stores the enum value (not its name), with no native enum type."""

    def values(cls: Any) -> list[str]:
        return [member.value for member in cls]

    return SAEnum(
        enum_cls,
        native_enum=False,
        values_callable=values,
        length=32,
        validate_strings=True,
    )
