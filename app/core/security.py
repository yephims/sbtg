"""Безопасность: одноразовые magic-ссылки и подпись сессионной куки."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone  # noqa: UP017

from itsdangerous import BadSignature, SignatureExpired, TimestampSigner
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import MagicToken

TOKEN_BYTES = 32
MAGIC_TOKEN_TTL_MINUTES = 5
SESSION_TTL_MINUTES = 1440  # 24 часа


def make_signer() -> TimestampSigner:
    return TimestampSigner(settings.SECRET_KEY)


def generate_token() -> str:
    """Криптографически стойкий случайный токен для magic-ссылки."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    """Хэш токена для хранения в БД."""
    return hashlib.sha256(token.encode()).hexdigest()


def sign_session(value: str) -> str:
    """Подписать значение сессионной куки (не одноразовое!)."""
    return make_signer().sign(value.encode()).decode()


def unsign_session(signed: str) -> str | None:
    """Проверить подпись сессионной куки. Возвращает значение или None."""
    try:
        return make_signer().unsign(signed.encode(), max_age=SESSION_TTL_MINUTES * 60).decode()
    except (BadSignature, SignatureExpired):
        return None


def make_expires_at() -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=MAGIC_TOKEN_TTL_MINUTES)  # noqa: UP017


async def consume_magic_token(
    session: AsyncSession,
    *,
    token_hash: str,
) -> bool:
    """Атомарно погасить одноразовый токен.

    Обновляет строку только если токен ещё не использован и не истёк.
    Возвращает True, если погашение прошло успешно.
    """
    now = datetime.now(timezone.utc)  # noqa: UP017
    stmt = (
        update(MagicToken)
        .where(
            MagicToken.token_hash == token_hash,
            MagicToken.used_at.is_(None),
            MagicToken.expires_at > now,
        )
        .values(used_at=now)
    )
    result = await session.execute(stmt)
    await session.commit()
    return result.rowcount > 0
