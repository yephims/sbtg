"""Тесты защиты админ-хендлеров: самоблокировка, последний админ, смена своей роли."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.bot.handlers.admin import AdminService


@pytest.fixture
def admin_service():
    session = MagicMock()
    user_repo = MagicMock()
    shift_repo = MagicMock()
    session.execute = AsyncMock()
    service = AdminService(session)
    service.user_repo = user_repo
    service.shift_repo = shift_repo
    return service


def _mock_execute_scalar(result_value):
    """Настроить session.execute для возврата скалярного результата."""
    result = MagicMock()
    result.scalar = MagicMock(return_value=result_value)
    return result


def _mock_execute_scalars(scalars_list):
    """Настроить session.execute для возврата списка через scalars().all()."""
    result = MagicMock()
    scalars = MagicMock()
    scalars.all = MagicMock(return_value=scalars_list)
    result.scalars = MagicMock(return_value=scalars)
    return result


@pytest.mark.asyncio
async def test_set_user_role_cannot_change_own_role(admin_service) -> None:
    """Нельзя изменить свою роль."""
    with pytest.raises(ValueError, match="свою роль"):
        await admin_service.set_user_role(target_user_id=1, role="manager", admin_user_id=1)


@pytest.mark.asyncio
async def test_block_user_cannot_block_self(admin_service) -> None:
    """Нельзя заблокировать себя."""
    with pytest.raises(ValueError, match="себя"):
        await admin_service.block_user(target_user_id=1, admin_user_id=1)


@pytest.mark.asyncio
async def test_block_user_cannot_block_last_active_admin(admin_service) -> None:
    """Нельзя заблокировать последнего активного администратора."""
    user = MagicMock()
    user.role = "admin"
    user.is_active = True

    admin_service.user_repo.get_by_id = AsyncMock(return_value=user)

    admin_service.session.execute = AsyncMock(return_value=_mock_execute_scalar(1))

    with pytest.raises(ValueError, match="последнего активного администратора"):
        await admin_service.block_user(target_user_id=1, admin_user_id=2)


@pytest.mark.asyncio
async def test_block_user_allows_blocking_non_last_admin(admin_service) -> None:
    """Можно заблокировать админа, если есть другие активные админы."""
    user = MagicMock()
    user.role = "admin"
    user.is_active = True

    admin_service.user_repo.get_by_id = AsyncMock(return_value=user)

    admin_service.session.execute = AsyncMock(
        side_effect=[
            _mock_execute_scalar(2),  # first call: admin count
            _mock_execute_scalars([]),  # second call: shifts
        ]
    )
    admin_service.shift_repo.close = AsyncMock()
    admin_service.session.commit = AsyncMock()

    await admin_service.block_user(target_user_id=1, admin_user_id=2)

    assert user.is_active is False
    admin_service.session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_block_non_admin_user(admin_service) -> None:
    """Можно заблокировать обычного пользователя (не админа)."""
    user = MagicMock()
    user.role = "worker"
    user.is_active = True

    admin_service.user_repo.get_by_id = AsyncMock(return_value=user)

    admin_service.session.execute = AsyncMock(return_value=_mock_execute_scalars([]))
    admin_service.shift_repo.close = AsyncMock()
    admin_service.session.commit = AsyncMock()

    await admin_service.block_user(target_user_id=1, admin_user_id=2)

    assert user.is_active is False
    admin_service.session.commit.assert_awaited_once()
