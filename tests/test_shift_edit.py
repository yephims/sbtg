"""Тесты ручной правки смены сотрудником."""

from __future__ import annotations

import os
from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.timeutils import now_utc
from app.db.models import Site, User, WorkShift
from app.services.shift_service import ShiftService


@pytest.fixture
async def session():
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


async def _create_user(session, telegram_id: int) -> User:
    user = User(
        telegram_id=telegram_id,
        full_name="Test Worker",
        role="worker",
        is_active=True,
        is_approved=True,
    )
    session.add(user)
    await session.flush()
    return user


async def _create_site(session) -> Site:
    site = Site(name="Test Site", address="Test Address", is_active=True)
    session.add(site)
    await session.flush()
    return site


async def _create_closed_shift(session, user: User, site: Site) -> WorkShift:
    end = now_utc() - timedelta(hours=1)
    shift = WorkShift(
        user_id=user.id,
        site_id=site.id,
        start_time=end - timedelta(hours=8),
        end_time=end,
        closed_at=end,
        status="completed",
    )
    session.add(shift)
    await session.commit()
    return shift


@pytest.mark.asyncio
async def test_update_shift_times_marks_manual(session):
    service = ShiftService(session)
    user = await _create_user(session, telegram_id=9001)
    site = await _create_site(session)
    shift = await _create_closed_shift(session, user, site)

    new_start = shift.start_time - timedelta(hours=1)
    new_end = shift.end_time + timedelta(hours=1)

    updated = await service.update_shift(
        shift_id=shift.id,
        user_id=user.id,
        start_time=new_start,
        end_time=new_end,
    )

    assert updated.start_time == new_start
    assert updated.end_time == new_end
    assert updated.is_manually_edited is True
    assert updated.edited_by_id == user.id
    assert updated.edited_at is not None


@pytest.mark.asyncio
async def test_update_shift_description_only(session):
    service = ShiftService(session)
    user = await _create_user(session, telegram_id=9002)
    site = await _create_site(session)
    shift = await _create_closed_shift(session, user, site)

    updated = await service.update_shift(
        shift_id=shift.id,
        user_id=user.id,
        description="Fixed description",
    )

    assert updated.description == "Fixed description"
    assert updated.is_manually_edited is True


@pytest.mark.asyncio
async def test_update_shift_rejects_end_before_start(session):
    service = ShiftService(session)
    user = await _create_user(session, telegram_id=9003)
    site = await _create_site(session)
    shift = await _create_closed_shift(session, user, site)

    with pytest.raises(ValueError, match="after start time"):
        await service.update_shift(
            shift_id=shift.id,
            user_id=user.id,
            end_time=shift.start_time - timedelta(hours=1),
        )


@pytest.mark.asyncio
async def test_update_shift_rejects_too_long(session):
    service = ShiftService(session)
    user = await _create_user(session, telegram_id=9004)
    site = await _create_site(session)
    shift = await _create_closed_shift(session, user, site)

    with pytest.raises(ValueError, match="longer than"):
        await service.update_shift(
            shift_id=shift.id,
            user_id=user.id,
            start_time=shift.end_time - timedelta(hours=30),
        )


@pytest.mark.asyncio
async def test_update_shift_rejects_foreign_shift(session):
    service = ShiftService(session)
    owner = await _create_user(session, telegram_id=9005)
    other = await _create_user(session, telegram_id=9006)
    site = await _create_site(session)
    shift = await _create_closed_shift(session, owner, site)

    with pytest.raises(ValueError, match="another user"):
        await service.update_shift(
            shift_id=shift.id,
            user_id=other.id,
            description="hack",
        )


@pytest.mark.asyncio
async def test_update_shift_rejects_active_shift(session):
    service = ShiftService(session)
    user = await _create_user(session, telegram_id=9007)
    site = await _create_site(session)
    shift = await service.open_shift(user_id=user.id, site_id=site.id)

    with pytest.raises(ValueError, match="still active"):
        await service.update_shift(
            shift_id=shift.id,
            user_id=user.id,
            description="too early",
        )


@pytest.mark.asyncio
async def test_add_photo_to_shift(session):
    service = ShiftService(session)
    user = await _create_user(session, telegram_id=9008)
    site = await _create_site(session)
    shift = await _create_closed_shift(session, user, site)

    photo = await service.add_photo_to_shift(
        shift_id=shift.id,
        user_id=user.id,
        tg_file_id="file-1",
        local_path="media/1/2026-11-18/file-1.jpg",
    )

    assert photo.shift_id == shift.id
    assert photo.local_path.endswith("file-1.jpg")


@pytest.mark.asyncio
async def test_add_photo_rejects_foreign_shift(session):
    service = ShiftService(session)
    owner = await _create_user(session, telegram_id=9009)
    other = await _create_user(session, telegram_id=9010)
    site = await _create_site(session)
    shift = await _create_closed_shift(session, owner, site)

    with pytest.raises(ValueError, match="another user"):
        await service.add_photo_to_shift(
            shift_id=shift.id,
            user_id=other.id,
            tg_file_id="file-2",
            local_path="media/1/2026-11-18/file-2.jpg",
        )
