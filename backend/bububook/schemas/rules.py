"""Schemas for categorization rules and for a categorization run."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from bububook.models.enums import Scope
from bububook.schemas.imports import DbId
from bububook.services.categorize import Mode

Pattern = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=255)]


class RuleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Text to find in the description (case and spacing are ignored), or a regular
    # expression when `is_regex` is true.
    pattern: Pattern
    is_regex: bool = False
    category_id: DbId
    # When set, matching transactions also get this scope.
    scope: Scope | None = None
    priority: int = Field(default=0, ge=-1000, le=1000)
    # Also recategorize the transactions that already exist (never the hand-picked ones).
    apply_to_existing: bool = True


class RuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pattern: str
    is_regex: bool
    category_id: int
    scope: Scope | None
    priority: int
    created_at: datetime
    updated_at: datetime


class RuleCreated(RuleRead):
    # Existing transactions that now follow the rules.
    applied_count: int = 0


class CategorizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # pending: rows nobody categorized yet. all: everything except the user's own choices.
    mode: Mode = Mode.PENDING
    # False keeps the run local (rules and keywords only) even when AI is configured.
    use_ai: bool = True


class CategorizeResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    examined: int
    by_rule: int
    by_keyword: int
    by_ai: int
    fallback: int
    ai_error: str | None
