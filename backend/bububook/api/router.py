"""Root API router. Every feature router is included here under /api."""

from fastapi import APIRouter

from bububook.api import accounts, categories, health

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(accounts.router)
api_router.include_router(categories.router)
