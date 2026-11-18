"""SQLAlchemy models. Importing this package registers every table on Base.metadata."""

from bububook.core.db import Base
from bububook.models.tables import (
    Account,
    AllocationStrategy,
    Category,
    DailyCheckin,
    Fund,
    ImportFile,
    IncomeAllocation,
    IncomeReminder,
    LifePlan,
    MoodSnapshot,
    Rule,
    Setting,
    Transaction,
)

__all__ = [
    "Account",
    "AllocationStrategy",
    "Base",
    "Category",
    "DailyCheckin",
    "Fund",
    "ImportFile",
    "IncomeAllocation",
    "IncomeReminder",
    "LifePlan",
    "MoodSnapshot",
    "Rule",
    "Setting",
    "Transaction",
]
