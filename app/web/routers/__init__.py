"""Веб-роутеры панели."""

from app.web.routers.auth import router as auth_router
from app.web.routers.dashboard import router as dashboard_router
from app.web.routers.photos import router as photos_router
from app.web.routers.shifts import router as shifts_router
from app.web.routers.sites import router as sites_router
from app.web.routers.workers import router as workers_router

__all__ = [
    "auth_router",
    "dashboard_router",
    "photos_router",
    "shifts_router",
    "sites_router",
    "workers_router",
]
