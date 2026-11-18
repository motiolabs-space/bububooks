"""Root API router. Every feature router is included here under /api."""

from fastapi import APIRouter

from bububook.api import health

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
