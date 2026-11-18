"""Роутеры бота."""

from app.bot.handlers.admin import router as admin_router
from app.bot.handlers.manager import router as manager_router
from app.bot.handlers.panel import router as panel_router
from app.bot.handlers.shift import router as shift_router
from app.bot.handlers.start import router as start_router

__all__ = [
    "admin_router",
    "manager_router",
    "panel_router",
    "shift_router",
    "start_router",
]
