"""Дашборд: активные смены, сводка по объектам."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from app.core.timeutils import utc_to_local
from app.db.models import Site, User, UserRole
from app.db.repositories.shift_repository import ShiftRepository
from app.db.repositories.site_repository import SiteRepository
from app.db.repositories.user_repository import UserRepository
from app.db.session import async_session_maker
from app.web.routers.auth import require_manager_or_admin
from app.web.templating import templates

router = APIRouter()


@router.get("/dashboard")
async def dashboard(
    request: Request,
    current_user: User = Depends(require_manager_or_admin),
) -> object:
    """Главная страница: список активных смен и краткая статистика."""
    async with async_session_maker() as session:
        shift_repo = ShiftRepository(session)
        shifts = await shift_repo.list_all()
        active_shifts = [s for s in shifts if s.closed_at is None]

        active_details = []
        for shift in active_shifts:
            user_result = await session.execute(select(User).where(User.id == shift.user_id))
            user = user_result.scalar_one_or_none()
            site_result = await session.execute(select(Site).where(Site.id == shift.site_id))
            site = site_result.scalar_one_or_none()
            active_details.append(
                {
                    "shift": shift,
                    "user": user,
                    "site": site,
                    "start_local": utc_to_local(shift.start_time),
                }
            )

        all_users = await UserRepository(session).list_all()
        workers = [u for u in all_users if u.role == UserRole.WORKER]
        total_users = len(workers)
        active_users = len([u for u in workers if u.is_active])
        total_sites = len(await SiteRepository(session).list_all())

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "current_user": current_user,
            "active_shifts": active_details,
            "total_users": total_users,
            "active_users": active_users,
            "total_sites": total_sites,
        },
    )
