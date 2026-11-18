"""Репозиторий магических токенов."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import MagicToken


class MagicTokenRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        *,
        token_hash: str,
        user_id: int,
        expires_at: datetime,
    ) -> MagicToken:
        token = MagicToken(
            token_hash=token_hash,
            user_id=user_id,
            expires_at=expires_at,
            used_at=None,
        )
        self.session.add(token)
        await self.session.flush()
        return token

    async def get_by_hash(self, token_hash: str) -> MagicToken | None:
        result = await self.session.execute(
            select(MagicToken).where(MagicToken.token_hash == token_hash)
        )
        return result.scalar_one_or_none()
