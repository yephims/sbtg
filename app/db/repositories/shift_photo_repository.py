"""Репозиторий фотографий смен."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ShiftPhoto


class ShiftPhotoRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        *,
        shift_id: int,
        tg_file_id: str,
        local_path: str,
    ) -> ShiftPhoto:
        photo = ShiftPhoto(
            shift_id=shift_id,
            tg_file_id=tg_file_id,
            local_path=local_path,
        )
        self.session.add(photo)
        await self.session.flush()
        return photo

    async def get_by_shift(self, shift_id: int) -> list[ShiftPhoto]:
        result = await self.session.execute(
            select(ShiftPhoto).where(ShiftPhoto.shift_id == shift_id)
        )
        return list(result.scalars().all())

    async def get_by_id(self, photo_id: int) -> ShiftPhoto | None:
        result = await self.session.execute(
            select(ShiftPhoto).where(ShiftPhoto.id == photo_id)
        )
        return result.scalar_one_or_none()
