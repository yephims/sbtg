"""Веб-панель на FastAPI: дашборд, объекты, работники, смены, фото."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.web.routers import auth, dashboard, photos, shifts, sites, workers

app = FastAPI(title="SBTG Web Panel")

app.mount("/static", StaticFiles(directory="app/web/static"), name="static")
app.mount("/media", StaticFiles(directory=settings.MEDIA_DIR), name="media")

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(sites.router)
app.include_router(workers.router)
app.include_router(shifts.router)
app.include_router(photos.router)


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    """Перенаправление на дашборд."""
    return RedirectResponse(url="/dashboard")
