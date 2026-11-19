"""Model behavior that later phases rely on."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from bububook.core.db import local_date
from bububook.models import (
    Account,
    AllocationStrategy,
    Category,
    DailyCheckin,
    Fund,
    ImportFile,
    IncomeAllocation,
    MoodSnapshot,
    Setting,
    Transaction,
)
from bububook.models.enums import (
    AccountType,
    CategoryKind,
    CheckinKind,
    ImportStatus,
    Mood,
    Scope,
    TransactionType,
)


def _transaction(dedup_hash: str, **overrides: object) -> Transaction:
    values: dict[str, object] = {
        "date": date(2026, 11, 1),
        "type": TransactionType.PENGELUARAN,
        "amount": -25_000,
        "description": "Nasi goreng",
        "dedup_hash": dedup_hash,
    }
    values.update(overrides)
    return Transaction(**values)


def test_defaults_and_timestamps(session: Session) -> None:
    account = Account(name="Dompet", type=AccountType.CASH)
    session.add(account)
    session.commit()
    assert account.id is not None
    assert account.currency == "IDR"
    assert account.created_at.tzinfo is not None
    assert account.created_at.utcoffset() == timedelta(0)
    assert account.updated_at >= account.created_at


def test_updated_at_moves_on_change(session: Session) -> None:
    account = Account(name="Dompet", type=AccountType.CASH)
    session.add(account)
    session.commit()
    account.updated_at = datetime(2020, 1, 1, tzinfo=UTC)
    session.commit()
    account.name = "Dompet Harian"
    session.commit()
    session.refresh(account)
    assert account.updated_at > datetime(2020, 1, 1, tzinfo=UTC)


def test_timestamps_are_normalized_to_utc(session: Session) -> None:
    jakarta = timezone(timedelta(hours=7))
    account = Account(
        name="Dompet",
        type=AccountType.CASH,
        created_at=datetime(2026, 11, 19, 7, 0, tzinfo=jakarta),
    )
    session.add(account)
    session.commit()
    session.expire_all()
    loaded = session.get(Account, account.id)
    assert loaded is not None
    assert loaded.created_at == datetime(2026, 11, 19, 0, 0, tzinfo=UTC)


def test_enums_are_stored_as_their_values(session: Session) -> None:
    session.add(Account(name="Kartu", type=AccountType.CREDIT_CARD))
    session.commit()
    stored = session.execute(text("SELECT type FROM accounts")).scalar_one()
    assert stored == "credit_card"


def test_transaction_defaults(session: Session) -> None:
    transaction = _transaction("a" * 64)
    session.add(transaction)
    session.commit()
    assert transaction.scope == Scope.PRIBADI
    assert transaction.is_emergency is False
    assert transaction.account_id is None
    assert transaction.categorized_by is None


def test_amounts_hold_values_beyond_32_bits(session: Session) -> None:
    session.add(_transaction("b" * 64, type=TransactionType.PEMASUKAN, amount=75_000_000_000))
    session.commit()
    session.expire_all()
    assert session.scalars(select(Transaction.amount)).one() == 75_000_000_000


def test_dedup_hash_is_unique(session: Session) -> None:
    session.add(_transaction("c" * 64))
    session.commit()
    session.add(_transaction("c" * 64))
    with pytest.raises(IntegrityError):
        session.commit()


def test_import_file_sha256_is_unique(session: Session) -> None:
    session.add(ImportFile(filename="a.csv", sha256="d" * 64, source_type="generic_csv"))
    session.commit()
    first = session.scalars(select(ImportFile)).one()
    assert first.status == ImportStatus.PENDING
    assert first.row_count == 0
    session.add(ImportFile(filename="b.csv", sha256="d" * 64, source_type="generic_csv"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_foreign_keys_are_enforced(session: Session) -> None:
    session.add(_transaction("e" * 64, account_id=999))
    with pytest.raises(IntegrityError):
        session.commit()


def test_one_checkin_per_day(session: Session) -> None:
    session.add(DailyCheckin(date=date(2026, 11, 1), kind=CheckinKind.RECORDED))
    session.commit()
    session.add(DailyCheckin(date=date(2026, 11, 1), kind=CheckinKind.NO_TRANSACTION_TODAY))
    with pytest.raises(IntegrityError):
        session.commit()


def test_setting_key_is_unique(session: Session) -> None:
    session.add(Setting(key="mascot", value="bubu"))
    session.commit()
    session.add(Setting(key="mascot", value="lain"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_fund_key_is_unique_within_a_strategy_only(session: Session) -> None:
    first = AllocationStrategy(name="A", effective_from=date(2026, 1, 1))
    first.funds = [Fund(key="harian", name="Harian", percent=10_000)]
    second = AllocationStrategy(name="B", effective_from=date(2026, 2, 1))
    second.funds = [Fund(key="harian", name="Harian", percent=10_000)]
    session.add_all([first, second])
    session.commit()  # the same key in another version is fine
    assert first.funds[0].carry_over is True
    assert first.is_modified is False

    first.funds.append(Fund(key="harian", name="Kembar", percent=0))
    with pytest.raises(IntegrityError):
        session.commit()


def test_funds_come_back_in_sort_order_and_go_with_their_strategy(session: Session) -> None:
    strategy = AllocationStrategy(name="A", effective_from=date(2026, 1, 1))
    strategy.funds = [
        Fund(key="b", name="B", percent=4000, sort_order=1),
        Fund(key="a", name="A", percent=6000, sort_order=0),
    ]
    session.add(strategy)
    session.commit()
    session.expire_all()
    loaded = session.scalars(select(AllocationStrategy)).one()
    assert [fund.key for fund in loaded.funds] == ["a", "b"]

    session.delete(loaded)
    session.commit()
    assert session.scalars(select(Fund)).all() == []


def test_income_allocation_has_one_row_per_fund(session: Session) -> None:
    income = _transaction("f" * 64, type=TransactionType.PEMASUKAN, amount=10_000_000)
    session.add(income)
    session.commit()
    session.add(IncomeAllocation(transaction_id=income.id, fund_key="emas", amount=1_000_000))
    session.commit()
    session.add(IncomeAllocation(transaction_id=income.id, fund_key="emas", amount=1))
    with pytest.raises(IntegrityError):
        session.commit()


def test_mood_reasons_round_trip_as_json(session: Session) -> None:
    session.add(
        MoodSnapshot(
            date=date(2026, 11, 1),
            mood=Mood.SENANG,
            kenyang=100,
            disiplin=90,
            streak=3,
            reasons=["Sudah mencatat hari ini"],
        )
    )
    session.commit()
    session.expire_all()
    snapshot = session.scalars(select(MoodSnapshot)).one()
    assert snapshot.mood == Mood.SENANG
    assert snapshot.reasons == ["Sudah mencatat hari ini"]


def test_category_parent_link(session: Session) -> None:
    parent = Category(name="Makanan", kind=CategoryKind.EXPENSE, fund_key="merah")
    session.add(parent)
    session.flush()
    session.add(
        Category(name="Jajan", kind=CategoryKind.EXPENSE, fund_key="merah", parent_id=parent.id)
    )
    session.commit()
    child = session.scalars(select(Category).where(Category.name == "Jajan")).one()
    assert child.parent_id == parent.id


def test_local_date_reads_a_stored_moment_in_local_time() -> None:
    # E2E finding B4: 05:08 on 20 November in Jakarta is 22:08 on the 19th in UTC.
    moment = datetime(2026, 11, 19, 22, 8, tzinfo=UTC)
    assert local_date(moment) == moment.astimezone().date()
    assert local_date(moment.replace(tzinfo=None)) == local_date(moment)
    jakarta = timezone(timedelta(hours=7))
    assert moment.astimezone(jakarta).date().isoformat() == "2026-11-20"
    # Noon UTC is the same day in (nearly) every zone.
    assert local_date(datetime(2026, 11, 19, 12, tzinfo=UTC)).isoformat() == "2026-11-19"
