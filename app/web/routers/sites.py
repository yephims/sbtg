"""CRUD объектов: список, создание, редактирование, архивация."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse

from app.db.models import User
from app.db.repositories.site_repository import SiteRepository
from app.db.session import async_session_maker
from app.web.routers.auth import require_admin, require_manager_or_admin
from app.web.templating import templates

router = APIRouter()


@router.get("/sites")
async def sites_list(
    request: Request,
    current_user: User = Depends(require_manager_or_admin),
) -> object:
    """Список всех объектов."""
    async with async_session_maker() as session:
        sites = await SiteRepository(session).list_all()
    return templates.TemplateResponse(
        "sites.html",
        {"request": request, "current_user": current_user, "sites": sites},
    )


@router.get("/sites/new")
async def sites_new(
    request: Request,
    current_user: User = Depends(require_admin),
) -> object:
    """Форма создания объекта."""
    return templates.TemplateResponse(
        "site_form.html",
        {"request": request, "current_user": current_user, "site": None},
    )


@router.post("/sites/new")
async def sites_create(
    name: str = Form(...),
    address: str = Form(""),
    current_user: User = Depends(require_admin),
) -> RedirectResponse:
    async with async_session_maker() as session:
        await SiteRepository(session).create(
            name=name,
            address=address or None,
            is_active=True,
        )
        await session.commit()
    return RedirectResponse(url="/sites", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/sites/{site_id}/edit")
async def sites_edit(
    site_id: int,
    request: Request,
    current_user: User = Depends(require_admin),
) -> object:
    """Форма редактирования объекта."""
    async with async_session_maker() as session:
        site = await SiteRepository(session).get_by_id(site_id)
        if site is None:
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail="Site not found")
    return templates.TemplateResponse(
        "site_form.html",
        {"request": request, "current_user": current_user, "site": site},
    )


@router.post("/sites/{site_id}/edit")
async def sites_update(
    site_id: int,
    name: str = Form(...),
    address: str = Form(""),
    is_active: bool = Form(False),
    current_user: User = Depends(require_admin),
) -> RedirectResponse:
    async with async_session_maker() as session:
        site = await SiteRepository(session).get_by_id(site_id)
        if site is None:
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail="Site not found")
        site.name = name
        site.address = address or None
        site.is_active = is_active
        await session.commit()
    return RedirectResponse(url="/sites", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/sites/{site_id}/delete")
async def sites_delete(
    site_id: int,
    current_user: User = Depends(require_admin),
) -> RedirectResponse:
    """Архивация объекта (is_active = False) с закрытием активных смен."""
    from app.services.shift_service import ShiftService

    async with async_session_maker() as session:
        site = await SiteRepository(session).get_by_id(site_id)
        if site is None:
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail="Site not found")
        service = ShiftService(session)
        await service.archive_site_and_close_shifts(site_id=site_id)
    return RedirectResponse(url="/sites", status_code=status.HTTP_303_SEE_OTHER)
