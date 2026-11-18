"""Root API router. Every feature router is included here under /api."""

from fastapi import APIRouter

from bububook.api import accounts, categories, health, imports, rules, transactions

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(accounts.router)
api_router.include_router(categories.router)
api_router.include_router(imports.router)
api_router.include_router(transactions.router)
api_router.include_router(rules.router)
