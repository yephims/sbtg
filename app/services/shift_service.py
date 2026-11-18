"""Сервис смен: открытие, закрытие, ручная правка, блокировка пользователя, архивация объекта."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeutils import ensure_utc, now_utc
from app.db.models import WorkShift
from app.db.repositories.shift_photo_repository import ShiftPhotoRepository
from app.db.repositories.shift_repository import ShiftRepository
from app.db.repositories.site_repository import SiteRepository
from app.db.repositories.user_repository import UserRepository

MAX_SHIFT_HOURS = 24
MAX_PHOTOS_PER_SHIFT = 10


class ShiftService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.shift_repo = ShiftRepository(session)
        self.photo_repo = ShiftPhotoRepository(session)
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

    async def update_shift(
        self,
        *,
        shift_id: int,
        user_id: int,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        description: str | None = None,
    ):
        """Ручная правка закрытой смены самим сотрудником.

        Помечает смену как изменённую вручную (is_manually_edited, edited_at, edited_by_id).
        """
        shift = await self.shift_repo.get_by_id(shift_id)
        if shift is None:
            raise ValueError(f"Shift {shift_id} not found")
        if shift.user_id != user_id:
            raise ValueError(f"Shift {shift_id} belongs to another user")
        if shift.closed_at is None:
            raise ValueError(f"Shift {shift_id} is still active")

        new_start = ensure_utc(start_time) if start_time is not None else shift.start_time
        new_end = ensure_utc(end_time) if end_time is not None else shift.end_time
        if new_end is None:
            raise ValueError(f"Shift {shift_id} has no end time")
        if new_end <= new_start:
            raise ValueError("End time must be after start time")
        if new_end - new_start > timedelta(hours=MAX_SHIFT_HOURS):
            raise ValueError(f"Shift cannot be longer than {MAX_SHIFT_HOURS} hours")
        if new_end > now_utc():
            raise ValueError("End time cannot be in the future")

        shift.start_time = new_start
        shift.end_time = new_end
        if description is not None:
            shift.description = description
        shift.is_manually_edited = True
        shift.edited_at = now_utc()
        shift.edited_by_id = user_id
        await self.session.commit()
        return shift

    async def add_photo_to_shift(
        self,
        *,
        shift_id: int,
        user_id: int,
        tg_file_id: str,
        local_path: str,
    ):
        """Добавить фото к своей смене (не более MAX_PHOTOS_PER_SHIFT)."""
        shift = await self.shift_repo.get_by_id(shift_id)
        if shift is None:
            raise ValueError(f"Shift {shift_id} not found")
        if shift.user_id != user_id:
            raise ValueError(f"Shift {shift_id} belongs to another user")

        photos = await self.photo_repo.get_by_shift(shift_id)
        if len(photos) >= MAX_PHOTOS_PER_SHIFT:
            raise ValueError(f"Shift {shift_id} already has {MAX_PHOTOS_PER_SHIFT} photos")

        photo = await self.photo_repo.create(
            shift_id=shift_id,
            tg_file_id=tg_file_id,
            local_path=local_path,
        )
        await self.session.commit()
        return photo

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
