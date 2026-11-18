"""Репозиторий пользователей."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User


class UserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        result = await self.session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, user_id: int) -> User | None:
        result = await self.session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        telegram_id: int,
        full_name: str,
        phone: str | None = None,
        role: str = "worker",
        hourly_rate: float = 0.0,
        is_active: bool = True,
        is_approved: bool = False,
    ) -> User:
        user = User(
            telegram_id=telegram_id,
            full_name=full_name,
            phone=phone,
            role=role,
            hourly_rate=hourly_rate,
            is_active=is_active,
            is_approved=is_approved,
        )
        self.session.add(user)
        await self.session.flush()
        return user

    async def set_role(self, user_id: int, role: str) -> User | None:
        user = await self.get_by_id(user_id)
        if user is None:
            return None
        user.role = role  # type: ignore[assignment]
        await self.session.flush()
        return user

    async def set_active(self, user_id: int, is_active: bool) -> User | None:
        user = await self.get_by_id(user_id)
        if user is None:
            return None
        user.is_active = is_active
        await self.session.flush()
        return user

    async def set_approved(self, user_id: int, is_approved: bool) -> User | None:
        user = await self.get_by_id(user_id)
        if user is None:
            return None
        user.is_approved = is_approved
        await self.session.flush()
        return user

    async def set_hourly_rate(self, user_id: int, rate: float) -> User | None:
        if rate < 0:
            raise ValueError("Ставка должна быть >= 0")
        user = await self.get_by_id(user_id)
        if user is None:
            return None
        user.hourly_rate = rate
        await self.session.flush()
        return user

    async def list_all(self) -> list[User]:
        result = await self.session.execute(select(User))
        return list(result.scalars().all())
