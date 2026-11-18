"""Репозиторий объектов."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Site


class SiteRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, site_id: int) -> Site | None:
        result = await self.session.execute(select(Site).where(Site.id == site_id))
        return result.scalar_one_or_none()

    async def create(self, *, name: str, address: str | None = None, is_active: bool = True) -> Site:
        site = Site(name=name, address=address, is_active=is_active)
        self.session.add(site)
        await self.session.flush()
        return site

    async def set_active(self, site_id: int, is_active: bool) -> Site | None:
        site = await self.get_by_id(site_id)
        if site is None:
            return None
        site.is_active = is_active
        await self.session.flush()
        return site

    async def list_all(self, active_only: bool = False) -> list[Site]:
        stmt = select(Site)
        if active_only:
            stmt = stmt.where(Site.is_active == True)  # noqa: E712
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
