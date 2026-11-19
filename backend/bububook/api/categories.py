"""Categories endpoints."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from bububook.api.deps import PathId
from bububook.core.db import get_session
from bububook.models import Category
from bububook.models.enums import CategoryKind
from bububook.schemas.categories import CategoryCreate, CategoryRead, CategoryUpdate
from bububook.services import categories as service

router = APIRouter(prefix="/categories", tags=["categories"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.get("", response_model=list[CategoryRead])
def list_categories(session: SessionDep, kind: CategoryKind | None = None) -> Sequence[Category]:
    """Flat list; subcategories point to their parent with `parent_id`."""
    return service.list_categories(session, kind)


@router.post("", response_model=CategoryRead, status_code=status.HTTP_201_CREATED)
def create_category(data: CategoryCreate, session: SessionDep) -> Category:
    return service.create_category(session, data)


@router.get("/{category_id}", response_model=CategoryRead)
def get_category(category_id: PathId, session: SessionDep) -> Category:
    return service.get_category(session, category_id)


@router.patch("/{category_id}", response_model=CategoryRead)
def update_category(category_id: PathId, data: CategoryUpdate, session: SessionDep) -> Category:
    return service.update_category(session, category_id, data)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(category_id: PathId, session: SessionDep) -> Response:
    service.delete_category(session, category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
