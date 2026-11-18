"""Тесты на PostgreSQL: частичный уникальный индекс, consume_magic_token, просроченный токен."""

from __future__ import annotations

import os
from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import consume_magic_token, hash_token
from app.core.timeutils import now_utc
from app.db.models import MagicToken, Site, User, WorkShift


@pytest.fixture
async def session():
    database_url = os.environ.get(
        "DATABASE_URL", "postgresql+asyncpg://tracker:tracker@localhost:5433/tracker"
    )
    engine = create_async_engine(database_url, echo=False, pool_pre_ping=False)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        # Очистка таблиц перед каждым тестом для изоляции
        await session.execute(text("TRUNCATE magic_tokens, shift_photos, work_shifts, sites, users RESTART IDENTITY CASCADE"))
        await session.commit()
        yield session
        await session.close()
    await engine.dispose()


async def _create_user(session, telegram_id: int) -> User:
    user = User(
        telegram_id=telegram_id,
        full_name="Test User",
        role="worker",
        is_active=True,
        is_approved=False,
    )
    session.add(user)
    await session.flush()
    return user


async def _create_site(session) -> Site:
    site = Site(name="Test Site", address="Test Address", is_active=True)
    session.add(site)
    await session.flush()
    return site


@pytest.mark.asyncio
async def test_second_active_shift_rejected(session):
    """Вторая активная смена у того же пользователя отклоняется БД (partial unique index)."""
    user = await _create_user(session, telegram_id=1001)
    site = await _create_site(session)

    shift1 = WorkShift(
        user_id=user.id,
        site_id=site.id,
        start_time=now_utc(),
        status="active",
    )
    session.add(shift1)
    await session.flush()

    shift2 = WorkShift(
        user_id=user.id,
        site_id=site.id,
        start_time=now_utc(),
        status="active",
    )
    session.add(shift2)
    with pytest.raises(IntegrityError):
        await session.flush()


@pytest.mark.asyncio
async def test_closed_shift_allows_new_active(session):
    """После закрытой смены можно открыть новую у того же пользователя."""
    user = await _create_user(session, telegram_id=1002)
    site = await _create_site(session)

    shift1 = WorkShift(
        user_id=user.id,
        site_id=site.id,
        start_time=now_utc(),
        end_time=now_utc(),
        closed_at=now_utc(),
        close_reason="completed",
        status="completed",
    )
    session.add(shift1)
    await session.flush()

    shift2 = WorkShift(
        user_id=user.id,
        site_id=site.id,
        start_time=now_utc(),
        status="active",
    )
    session.add(shift2)
    await session.flush()
    assert shift2.id is not None


@pytest.mark.asyncio
async def test_consume_magic_token_twice(session):
    """consume_magic_token нельзя выполнить дважды для одного токена."""
    token = "test-token-twice"
    token_hash = hash_token(token)
    user = await _create_user(session, telegram_id=1003)

    token_row = MagicToken(
        token_hash=token_hash,
        user_id=user.id,
        expires_at=now_utc() + timedelta(minutes=10),
        used_at=None,
    )
    session.add(token_row)
    await session.commit()

    # Первый consume — успех
    result1 = await consume_magic_token(session, token_hash=token_hash)
    assert result1 is True

    # Второй consume — провал (уже использован)
    result2 = await consume_magic_token(session, token_hash=token_hash)
    assert result2 is False


@pytest.mark.asyncio
async def test_expired_token_not_accepted(session):
    """Просроченный токен не принимается consume_magic_token."""
    token = "test-token-expired"
    token_hash = hash_token(token)
    user = await _create_user(session, telegram_id=1004)

    token_row = MagicToken(
        token_hash=token_hash,
        user_id=user.id,
        expires_at=now_utc() - timedelta(minutes=1),  # уже истёк
        used_at=None,
    )
    session.add(token_row)
    await session.commit()

    result = await consume_magic_token(session, token_hash=token_hash)
    assert result is False
