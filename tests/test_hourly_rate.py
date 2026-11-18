"""Тесты для ставки сотрудника (hourly_rate)."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.models import User, UserRole
from app.db.repositories.user_repository import UserRepository


@pytest.fixture
async def session():
    database_url = os.environ.get(
        "DATABASE_URL", "postgresql+asyncpg://tracker:tracker@localhost:5433/tracker"
    )
    engine = create_async_engine(database_url, echo=False, pool_pre_ping=False)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        await session.execute(
            text("TRUNCATE users RESTART IDENTITY CASCADE")
        )
        await session.commit()
        yield session
        await session.close()
    await engine.dispose()


async def _create_user(session, telegram_id: int, role: str = "worker", is_active: bool = True) -> User:
    user = User(
        telegram_id=telegram_id,
        full_name="Test User",
        role=role,
        is_active=is_active,
        is_approved=True,
    )
    session.add(user)
    await session.flush()
    return user


@pytest.mark.asyncio
async def test_set_hourly_rate_saves(session):
    """Ставка сохраняется корректно."""
    user = await _create_user(session, telegram_id=3001, role="worker")
    repo = UserRepository(session)

    updated = await repo.set_hourly_rate(user.id, 150.50)
    await session.commit()

    assert updated is not None
    assert float(updated.hourly_rate) == 150.50

    # Проверяем, что значение сохранилось в БД
    user_after = await session.get(User, user.id)
    assert float(user_after.hourly_rate) == 150.50


@pytest.mark.asyncio
async def test_set_hourly_rate_default_zero(session):
    """По умолчанию ставка равна 0."""
    user = await _create_user(session, telegram_id=3002)
    assert float(user.hourly_rate) == 0.0


@pytest.mark.asyncio
async def test_set_hourly_rate_rejects_negative(session):
    """Отрицательная ставка отклоняется."""
    user = await _create_user(session, telegram_id=3003)
    repo = UserRepository(session)

    with pytest.raises(ValueError, match="Ставка должна быть >= 0"):
        await repo.set_hourly_rate(user.id, -50.0)

    # Ставка не изменилась
    user_after = await session.get(User, user.id)
    assert float(user_after.hourly_rate) == 0.0


@pytest.mark.asyncio
async def test_set_hourly_rate_user_not_found(session):
    """Ставка для несуществующего пользователя возвращает None."""
    repo = UserRepository(session)
    result = await repo.set_hourly_rate(99999, 100.0)
    assert result is None


@pytest.mark.asyncio
async def test_admin_service_set_hourly_rate_non_admin_cannot_change_own(session):
    """Нельзя изменить свою ставку через AdminService."""
    from app.bot.handlers.admin import AdminService

    user = await _create_user(session, telegram_id=3004, role="admin")
    service = AdminService(session)

    with pytest.raises(ValueError, match="Нельзя изменить свою ставку"):
        await service.set_hourly_rate(
            target_user_id=user.id, rate=200.0, admin_user_id=user.id
        )
