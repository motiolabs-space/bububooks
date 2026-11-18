"""Allocation strategy lookups. Editing and versioning arrive in Phase 4."""

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from bububook.models import AllocationStrategy


def get_active_strategy(session: Session) -> AllocationStrategy | None:
    """The newest active strategy version, with its funds loaded."""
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
