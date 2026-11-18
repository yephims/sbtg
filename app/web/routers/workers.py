"""Управление работниками: список, редактирование роли, блокировка."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse

from app.db.models import User, UserRole
from app.db.repositories.user_repository import UserRepository
from app.db.session import async_session_maker
from app.web.routers.auth import require_admin, require_manager_or_admin
from app.web.templating import templates

router = APIRouter()


@router.get("/workers")
async def workers_list(
    request: Request,
    current_user: User = Depends(require_manager_or_admin),
) -> object:
    """Список всех работников."""
    async with async_session_maker() as session:
        users = await UserRepository(session).list_all()
        workers = [u for u in users if u.role == UserRole.WORKER]
    return templates.TemplateResponse(
        "workers.html",
        {"request": request, "current_user": current_user, "workers": workers},
    )


@router.get("/workers/new")
async def workers_new(
    request: Request,
    current_user: User = Depends(require_admin),
) -> object:
    """Форма создания работника."""
    return templates.TemplateResponse(
        "worker_form.html",
        {"request": request, "current_user": current_user, "worker": None},
    )


@router.post("/workers/new")
async def workers_create(
    telegram_id: int = Form(...),
    full_name: str = Form(...),
    phone: str = Form(""),
    role: str = Form("worker"),
    hourly_rate: float = Form(0.0),
    current_user: User = Depends(require_admin),
) -> RedirectResponse:
    async with async_session_maker() as session:
        repo = UserRepository(session)
        existing = await repo.get_by_telegram_id(telegram_id)
        if existing is not None:
            from fastapi import HTTPException

            raise HTTPException(status_code=400, detail="User with this ID already exists")
        await repo.create(
            telegram_id=telegram_id,
            full_name=full_name,
            phone=phone or None,
            role=role,
            hourly_rate=hourly_rate,
            is_active=True,
            is_approved=True,
        )
        await session.commit()
    return RedirectResponse(url="/workers", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/workers/{user_id}/edit")
async def workers_edit(
    user_id: int,
    request: Request,
    current_user: User = Depends(require_admin),
) -> object:
    """Форма редактирования работника."""
    async with async_session_maker() as session:
        user = await UserRepository(session).get_by_id(user_id)
        if user is None:
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail="User not found")
    return templates.TemplateResponse(
        "worker_form.html",
        {"request": request, "current_user": current_user, "worker": user},
    )


@router.post("/workers/{user_id}/edit")
async def workers_update(
    user_id: int,
    full_name: str = Form(...),
    phone: str = Form(""),
    role: str = Form("worker"),
    hourly_rate: float = Form(0.0),
    is_active: bool = Form(False),
    is_approved: bool = Form(False),
    current_user: User = Depends(require_admin),
) -> RedirectResponse:
    async with async_session_maker() as session:
        repo = UserRepository(session)
        user = await repo.get_by_id(user_id)
        if user is None:
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail="User not found")
        user.full_name = full_name
        user.phone = phone or None
        user.role = role
        user.hourly_rate = hourly_rate
        user.is_active = is_active
        user.is_approved = is_approved
        await session.commit()
    return RedirectResponse(url="/workers", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/workers/{user_id}/delete")
async def workers_delete(
    user_id: int,
    current_user: User = Depends(require_admin),
) -> RedirectResponse:
    """Блокировка работника (is_active = False)."""
    async with async_session_maker() as session:
        repo = UserRepository(session)
        user = await repo.get_by_id(user_id)
        if user is None:
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail="User not found")
        user.is_active = False
        await session.commit()
    return RedirectResponse(url="/workers", status_code=status.HTTP_303_SEE_OTHER)
