"""Schemas for categories."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from bububook.models.enums import CategoryKind

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
FundKey = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Icon = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16)]
# 0 still means "no parent"; anything above the database integer range matches no row.
ParentId = Annotated[int, Field(ge=0, le=2_147_483_647)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    kind: CategoryKind
    parent_id: ParentId | None = None
    # Expense only. When left out, a subcategory takes the fund of its parent.
    fund_key: FundKey | None = None
    icon: Icon | None = None
    color: Color | None = None


class CategoryUpdate(BaseModel):
    """Partial update. `kind` cannot change once a category exists."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    parent_id: ParentId | None = None
    fund_key: FundKey | None = None
    icon: Icon | None = None
    color: Color | None = None

    @field_validator("name")
    @classmethod
    def _not_null(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("tidak boleh kosong")
        return value


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    kind: CategoryKind
    parent_id: int | None
    fund_key: str | None
    icon: str | None
    color: str | None
    created_at: datetime
    updated_at: datetime
