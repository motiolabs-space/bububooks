"""Rules endpoints, and the endpoint that runs categorization on existing transactions."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response, status
from sqlalchemy.orm import Session

from bububook.core.db import get_session
from bububook.models import Rule
from bububook.schemas.rules import (
    CategorizeRequest,
    CategorizeResult,
    RuleCreate,
    RuleCreated,
    RuleRead,
)
from bububook.services import rules as service
from bububook.services.categorize import CategorizeSummary, categorize_transactions

router = APIRouter(tags=["rules"])

SessionDep = Annotated[Session, Depends(get_session)]
RuleId = Annotated[int, Path(ge=1, le=2_147_483_647)]


@router.get("/rules", response_model=list[RuleRead])
def list_rules(session: SessionDep) -> Sequence[Rule]:
    """Highest priority first: the order in which the rules are tried."""
    return service.list_rules(session)


@router.post("/rules", response_model=RuleCreated, status_code=status.HTTP_201_CREATED)
def create_rule(data: RuleCreate, session: SessionDep) -> RuleCreated:
    rule, applied = service.create_rule(session, data)
    result = RuleCreated.model_validate(rule)
    result.applied_count = applied
    return result


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: RuleId, session: SessionDep) -> Response:
    service.delete_rule(session, rule_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/categorize", response_model=CategorizeResult)
def categorize(
    request: Request, session: SessionDep, data: CategorizeRequest | None = None
) -> CategorizeSummary:
    """Categorize transactions that already exist (for example after AI was switched on)."""
    options = data or CategorizeRequest()
    ai = getattr(request.app.state, "ai", None) if options.use_ai else None
    return categorize_transactions(session, ai, mode=options.mode)
