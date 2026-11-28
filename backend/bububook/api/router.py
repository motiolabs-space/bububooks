"""Root API router. Every feature router is included here under /api."""

from fastapi import APIRouter, Depends

from bububook.api import (
    accounts,
    addons,
    backup,
    categories,
    dashboard,
    health,
    imports,
    mood,
    plans,
    rules,
    strategies,
    transactions,
)
from bububook.api.deps import apply_due_strategy

api_router = APIRouter(prefix="/api", dependencies=[Depends(apply_due_strategy)])
api_router.include_router(health.router)
api_router.include_router(accounts.router)
api_router.include_router(categories.router)
api_router.include_router(imports.router)
api_router.include_router(transactions.router)
api_router.include_router(rules.router)
api_router.include_router(strategies.router)
api_router.include_router(plans.router)
api_router.include_router(dashboard.router)
api_router.include_router(mood.router)
api_router.include_router(backup.router)
api_router.include_router(addons.router)
