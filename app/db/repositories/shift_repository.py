"""Репозиторий смен."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import WorkShift


class ShiftRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_active_by_user(self, user_id: int) -> WorkShift | None:
        result = await self.session.execute(
            select(WorkShift).where(
                WorkShift.user_id == user_id,
                WorkShift.closed_at.is_(None),
            )
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, shift_id: int) -> WorkShift | None:
        result = await self.session.execute(
            select(WorkShift).where(WorkShift.id == shift_id)
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        user_id: int,
        site_id: int,
        start_time: datetime,
        status: str = "active",
    ) -> WorkShift:
        shift = WorkShift(
            user_id=user_id,
            site_id=site_id,
            start_time=start_time,
            status=status,
        )
        self.session.add(shift)
        await self.session.flush()
        return shift

    async def close(
        self,
        shift: WorkShift,
        *,
        end_time: datetime,
        closed_at: datetime,
        close_reason: str | None = None,
        status: str = "completed",
    ) -> WorkShift:
        shift.end_time = end_time
        shift.closed_at = closed_at
        shift.close_reason = close_reason
        shift.status = status  # type: ignore[assignment]
        await self.session.flush()
        return shift

    async def list_all(self) -> list[WorkShift]:
        result = await self.session.execute(select(WorkShift))
        return list(result.scalars().all())
