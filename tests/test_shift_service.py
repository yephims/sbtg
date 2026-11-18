"""Тесты сервисов на PostgreSQL: смены, блокировка, архивация."""

from __future__ import annotations

import pytest

from app.db.models import Site, User, WorkShift
from app.services.shift_service import ShiftService


@pytest.fixture
async def session():
    import os

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    database_url = os.environ.get(
        "DATABASE_URL", "postgresql+asyncpg://tracker:tracker@localhost:5433/tracker"
    )
    engine = create_async_engine(database_url, echo=False, pool_pre_ping=False)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        await session.execute(
            text("TRUNCATE magic_tokens, shift_photos, work_shifts, sites, users RESTART IDENTITY CASCADE")
        )
        await session.commit()
        yield session
        await session.close()
    await engine.dispose()


async def _create_user(session, telegram_id: int, is_active: bool = True) -> User:
    user = User(
        telegram_id=telegram_id,
        full_name="Test User",
        role="worker",
        is_active=is_active,
        is_approved=False,
    )
    session.add(user)
    await session.flush()
    return user


async def _create_site(session, is_active: bool = True) -> Site:
    site = Site(name="Test Site", address="Test Address", is_active=is_active)
    session.add(site)
    await session.flush()
    return site


@pytest.mark.asyncio
async def test_open_shift_success(session):
    service = ShiftService(session)
    user = await _create_user(session, telegram_id=2001)
    site = await _create_site(session)

    shift = await service.open_shift(user_id=user.id, site_id=site.id)
    assert shift.id is not None
    assert shift.status == "active"
    assert shift.closed_at is None


@pytest.mark.asyncio
async def test_open_shift_rejected_if_already_active(session):
    service = ShiftService(session)
    user = await _create_user(session, telegram_id=2002)
    site = await _create_site(session)

    await service.open_shift(user_id=user.id, site_id=site.id)

    with pytest.raises(ValueError, match="already has an active shift"):
        await service.open_shift(user_id=user.id, site_id=site.id)


@pytest.mark.asyncio
async def test_open_shift_rejected_if_user_inactive(session):
    service = ShiftService(session)
    user = await _create_user(session, telegram_id=2003, is_active=False)
    site = await _create_site(session)

    with pytest.raises(ValueError, match="is not active"):
        await service.open_shift(user_id=user.id, site_id=site.id)


@pytest.mark.asyncio
async def test_close_shift_records_utc(session):
    service = ShiftService(session)
    user = await _create_user(session, telegram_id=2004)
    site = await _create_site(session)

    shift = await service.open_shift(user_id=user.id, site_id=site.id)
    closed = await service.close_shift(shift_id=shift.id, description="done")

    assert closed.closed_at is not None
    assert closed.closed_at.tzinfo is not None
    assert closed.status == "completed"
    assert closed.description == "done"


@pytest.mark.asyncio
async def test_block_user_and_close_shifts(session):
    service = ShiftService(session)
    user = await _create_user(session, telegram_id=2005)
    site = await _create_site(session)

    shift = await service.open_shift(user_id=user.id, site_id=site.id)

    closed_count = await service.block_user_and_close_shifts(user_id=user.id)

    assert closed_count == 1
    user_after = await session.get(User, user.id)
    assert user_after.is_active is False
    assert shift.closed_at is not None
    assert shift.close_reason == "auto_closed_by_user_block"
    assert shift.status == "auto_closed"


@pytest.mark.asyncio
async def test_archive_site_and_close_shifts(session):
    service = ShiftService(session)
    user = await _create_user(session, telegram_id=2006)
    site = await _create_site(session)

    shift = await service.open_shift(user_id=user.id, site_id=site.id)

    closed_count = await service.archive_site_and_close_shifts(site_id=site.id)

    assert closed_count == 1
    site_after = await session.get(Site, site.id)
    assert site_after.is_active is False
    assert shift.closed_at is not None
    assert shift.close_reason == "auto_closed_by_project_archive"
    assert shift.status == "auto_closed"


@pytest.mark.asyncio
async def test_close_nonexistent_shift_rolls_back(session):
    """Откат: закрытие несуществующей смены не меняет состояние пользователя и существующих смен."""
    service = ShiftService(session)
    user = await _create_user(session, telegram_id=2007)
    site = await _create_site(session)

    shift = await service.open_shift(user_id=user.id, site_id=site.id)

    with pytest.raises(ValueError, match="not found"):
        await service.close_shift(shift_id=99999)

    # Пользователь всё ещё активен
    user_after = await session.get(User, user.id)
    assert user_after.is_active is True

    # Смена всё ещё открыта
    active = await session.get(WorkShift, shift.id)
    assert active.closed_at is None
