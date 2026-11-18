"""Сервис смен: открытие, закрытие, блокировка пользователя, архивация объекта."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeutils import now_utc
from app.db.models import WorkShift
from app.db.repositories.shift_repository import ShiftRepository
from app.db.repositories.site_repository import SiteRepository
from app.db.repositories.user_repository import UserRepository


class ShiftService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.shift_repo = ShiftRepository(session)
        self.user_repo = UserRepository(session)
        self.site_repo = SiteRepository(session)

    async def open_shift(self, *, user_id: int, site_id: int):
        """Открыть смену для пользователя.

        Ошибка если у пользователя уже есть активная смена
        или если пользователь is_active=False.
        """
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ValueError(f"User {user_id} not found")
        if not user.is_active:
            raise ValueError(f"User {user_id} is not active")

        active = await self.shift_repo.get_active_by_user(user_id)
        if active is not None:
            raise ValueError(f"User {user_id} already has an active shift")

        site = await self.site_repo.get_by_id(site_id)
        if site is None:
            raise ValueError(f"Site {site_id} not found")

        shift = await self.shift_repo.create(
            user_id=user_id,
            site_id=site_id,
            start_time=now_utc(),
            status="active",
        )
        await self.session.commit()
        return shift

    async def close_shift(
        self,
        *,
        shift_id: int,
        description: str | None = None,
        close_reason: str | None = None,
    ):
        """Закрыть смену. Записывает closed_at в UTC."""
        shift = await self.shift_repo.get_by_id(shift_id)
        if shift is None:
            raise ValueError(f"Shift {shift_id} not found")
        if shift.closed_at is not None:
            raise ValueError(f"Shift {shift_id} is already closed")

        end_time = now_utc()
        await self.shift_repo.close(
            shift,
            end_time=end_time,
            closed_at=end_time,
            close_reason=close_reason,
            status="completed",
        )
        if description is not None:
            shift.description = description
        await self.session.commit()
        return shift

    async def block_user_and_close_shifts(self, *, user_id: int) -> int:
        """Заблокировать пользователя и закрыть все его активные смены в одной транзакции.

        close_reason = 'auto_closed_by_user_block'.
        Возвращает количество закрытых смен.
        """
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ValueError(f"User {user_id} not found")
        if not user.is_active:
            raise ValueError(f"User {user_id} is already inactive")

        active_shifts = await self.session.execute(
            select(WorkShift).where(
                WorkShift.user_id == user_id,
                WorkShift.closed_at.is_(None),
            )
        )
        shifts = list(active_shifts.scalars().all())

        user.is_active = False
        now = now_utc()
        for shift in shifts:
            await self.shift_repo.close(
                shift,
                end_time=now,
                closed_at=now,
                close_reason="auto_closed_by_user_block",
                status="auto_closed",
            )

        await self.session.commit()
        return len(shifts)

    async def archive_site_and_close_shifts(self, *, site_id: int) -> int:
        """Заархивировать объект и закрыть все активные смены на нём в одной транзакции.

        close_reason = 'auto_closed_by_project_archive'.
        Возвращает количество закрытых смен.
        """
        site = await self.site_repo.get_by_id(site_id)
        if site is None:
            raise ValueError(f"Site {site_id} not found")
        if not site.is_active:
            raise ValueError(f"Site {site_id} is already inactive")

        active_shifts = await self.session.execute(
            select(WorkShift).where(
                WorkShift.site_id == site_id,
                WorkShift.closed_at.is_(None),
            )
        )
        shifts = list(active_shifts.scalars().all())

        site.is_active = False
        now = now_utc()
        for shift in shifts:
            await self.shift_repo.close(
                shift,
                end_time=now,
                closed_at=now,
                close_reason="auto_closed_by_project_archive",
                status="auto_closed",
            )

        await self.session.commit()
        return len(shifts)
