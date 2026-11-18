"""Таблица смен и экспорт xlsx (табель по месяцу)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.core.timeutils import now_utc, utc_to_local
from app.db.models import Site, User, UserRole
from app.db.repositories.shift_repository import ShiftRepository
from app.db.repositories.site_repository import SiteRepository
from app.db.repositories.user_repository import UserRepository
from app.db.session import async_session_maker
from app.services.report_service import ReportService
from app.web.routers.auth import require_manager_or_admin
from app.web.templating import templates

router = APIRouter()


def _parse_date_filter(
    date_filter: str | None,
    date_from: str | None,
    date_to: str | None,
) -> tuple[datetime | None, datetime | None]:
    """Распарсить фильтр дат. Возвращает (from_utc, to_utc)."""
    now = now_utc()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    if date_filter == "today":
        return today_start, today_start + timedelta(days=1)
    if date_filter == "week":
        week_start = today_start - timedelta(days=today_start.weekday())
        return week_start, week_start + timedelta(weeks=1)
    if date_filter == "past_week":
        week_start = today_start - timedelta(days=today_start.weekday() + 7)
        return week_start, week_start + timedelta(weeks=1)
    if date_filter == "month":
        month_start = today_start.replace(day=1)
        next_month = month_start.replace(day=28) + timedelta(days=4)
        month_end = next_month - timedelta(days=next_month.day)
        return month_start, month_end + timedelta(days=1)
    if date_filter == "custom" and date_from and date_to:
        from_dt = datetime.fromisoformat(date_from).replace(tzinfo=timezone.utc)
        to_dt = datetime.fromisoformat(date_to).replace(tzinfo=timezone.utc) + timedelta(days=1)
        return from_dt, to_dt
    return None, None


def _format_duration(start: datetime | None, end: datetime | None) -> str:
    """Форматировать продолжительность смены в часах и минутах."""
    if not start or not end:
        return "—"
    delta = end - start
    total_seconds = int(delta.total_seconds())
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    if hours > 0:
        return f"{hours} h {minutes} min"
    return f"{minutes} min"


@router.get("/shifts")
async def shifts_list(
    request: Request,
    current_user: User = Depends(require_manager_or_admin),
    site_id: str | None = None,
    worker_id: str | None = None,
    date_filter: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    year: int | None = None,
    month: int | None = None,
) -> object:
    """Таблица всех смен с фильтрами по объекту, сотруднику и дате."""
    now = now_utc()
    if year is None:
        year = utc_to_local(now).year
    if month is None:
        month = utc_to_local(now).month

    # site_id и worker_id приходят как строки из query params; пустая строка = None
    site_id_int = None
    if site_id and site_id.strip():
        try:
            site_id_int = int(site_id)
        except ValueError:
            site_id_int = None

    worker_id_int = None
    if worker_id and worker_id.strip():
        try:
            worker_id_int = int(worker_id)
        except ValueError:
            worker_id_int = None

    date_from_utc, date_to_utc = _parse_date_filter(date_filter, date_from, date_to)

    async with async_session_maker() as session:
        shift_repo = ShiftRepository(session)
        shifts = await shift_repo.list_all()

        # Фильтр по объекту
        if site_id_int is not None:
            shifts = [s for s in shifts if s.site_id == site_id_int]

        # Фильтр по сотруднику
        if worker_id_int is not None:
            shifts = [s for s in shifts if s.user_id == worker_id_int]

        # Фильтр по дате
        if date_from_utc is not None:
            shifts = [s for s in shifts if s.start_time and s.start_time >= date_from_utc]
        if date_to_utc is not None:
            shifts = [s for s in shifts if s.start_time and s.start_time < date_to_utc]

        shift_details = []
        for s in shifts:
            user_result = await session.execute(select(User).where(User.id == s.user_id))
            user = user_result.scalar_one_or_none()
            site_result = await session.execute(select(Site).where(Site.id == s.site_id))
            site = site_result.scalar_one_or_none()
            shift_details.append(
                {
                    "shift": s,
                    "user": user,
                    "site": site,
                    "start_local": utc_to_local(s.start_time) if s.start_time else None,
                    "end_local": utc_to_local(s.end_time) if s.end_time else None,
                    "duration": _format_duration(s.start_time, s.end_time),
                }
            )

        sites = await SiteRepository(session).list_all()
        workers = await UserRepository(session).list_all()
        workers = [w for w in workers if w.role == UserRole.WORKER]

    # Построить URL экспорта с текущими фильтрами
    export_params = []
    if site_id_int is not None:
        export_params.append(f"site_id={site_id_int}")
    if worker_id_int is not None:
        export_params.append(f"worker_id={worker_id_int}")
    export_params.append(f"year={year}")
    export_params.append(f"month={month}")
    export_url = "/shifts/export" + ("?" + "&".join(export_params) if export_params else "")

    return templates.TemplateResponse(
        "shifts.html",
        {
            "request": request,
            "current_user": current_user,
            "shifts": shift_details,
            "sites": sites,
            "workers": workers,
            "selected_site_id": site_id_int,
            "selected_worker_id": worker_id_int,
            "selected_date_filter": date_filter or "all",
            "selected_date_from": date_from or "",
            "selected_date_to": date_to or "",
            "selected_year": year,
            "selected_month": month,
            "export_url": export_url,
        },
    )


@router.get("/shifts/export")
async def shifts_export(
    current_user: User = Depends(require_manager_or_admin),
    site_id: str | None = None,
    worker_id: str | None = None,
    year: int | None = None,
    month: int | None = None,
) -> StreamingResponse:
    """Экспорт табеля за месяц в xlsx."""
    now = now_utc()
    if year is None:
        year = utc_to_local(now).year
    if month is None:
        month = utc_to_local(now).month

    site_id_int = None
    if site_id and site_id.strip():
        try:
            site_id_int = int(site_id)
        except ValueError:
            site_id_int = None

    worker_id_int = None
    if worker_id and worker_id.strip():
        try:
            worker_id_int = int(worker_id)
        except ValueError:
            worker_id_int = None

    async with async_session_maker() as session:
        service = ReportService(session)
        xlsx_bytes = await service.generate_timesheet(
            year=year,
            month=month,
            site_id=site_id_int,
            worker_id=worker_id_int,
        )

    filename = f"timesheet_{year}_{month:02d}.xlsx"
    return StreamingResponse(
        iter([xlsx_bytes]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
