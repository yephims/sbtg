"""Сервис отчётов: генерация табеля в xlsx."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models import User, UserRole, WorkShift
from app.db.repositories.shift_repository import ShiftRepository
from app.services.timesheet import build_timesheet_xlsx


class ReportService:
    def __init__(self, session):
        self.shift_repo = ShiftRepository(session)

    async def generate_timesheet(
        self,
        *,
        year: int,
        month: int,
        site_id: int | None = None,
        worker_id: int | None = None,
    ) -> bytes:
        """Генерация табеля за календарный месяц.

        Берёт смены с запасом ±1 день вокруг месяца (из-за разницы UTC и локального времени),
        фильтрацию по месяцу делает сама build_timesheet_xlsx по локальной дате начала смены.
        """
        # Запас ±1 день вокруг месяца
        month_start = datetime(year, month, 1, tzinfo=timezone.utc)
        if month == 12:
            month_end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
        else:
            month_end = datetime(year, month + 1, 1, tzinfo=timezone.utc)
        from_utc = month_start - timedelta(days=1)
        to_utc = month_end + timedelta(days=1)

        # Загружаем смены с подгрузкой site
        stmt = (
            select(WorkShift)
            .options(selectinload(WorkShift.site))
            .where(WorkShift.start_time >= from_utc, WorkShift.start_time < to_utc)
            .order_by(WorkShift.start_time.desc())
        )
        if site_id is not None:
            stmt = stmt.where(WorkShift.site_id == site_id)
        if worker_id is not None:
            stmt = stmt.where(WorkShift.user_id == worker_id)

        result = await self.shift_repo.session.execute(stmt)
        shifts = list(result.scalars().all())

        # Список работников: role=worker, отсортированные по full_name.
        # Блокированных включаем, только если у них есть смены в этом месяце.
        user_result = await self.shift_repo.session.execute(
            select(User).where(User.role == UserRole.WORKER).order_by(User.full_name)
        )
        all_workers = list(user_result.scalars().all())

        workers_with_shifts = {s.user_id for s in shifts}
        workers = [
            w for w in all_workers if w.is_active or w.id in workers_with_shifts
        ]

        return build_timesheet_xlsx(shifts=shifts, workers=workers, year=year, month=month)
