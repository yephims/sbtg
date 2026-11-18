"""Обработчик команды /start: регистрация пользователя."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.keyboards import (
    HOME_BUTTON,
    admin_menu_keyboard,
    main_menu_keyboard,
    manager_menu_keyboard,
)
from app.core.config import settings
from app.db.models import User, UserRole
from app.db.repositories.user_repository import UserRepository
from app.db.session import async_session_maker

router = Router()


def _registration_keyboard(user_id: int):
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Подтвердить", callback_data=f"reg:confirm:{user_id}")
    builder.button(text="❌ Отклонить", callback_data=f"reg:reject:{user_id}")
    builder.adjust(2)
    return builder.as_markup()


def role_menu_keyboard(user: User):
    """Клавиатура главного меню по роли пользователя."""
    role = str(user.role)
    if role == "admin":
        return admin_menu_keyboard()
    if role == "manager":
        return manager_menu_keyboard()
    return main_menu_keyboard()


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    state: FSMContext,
    current_user: User | None,
    user_repo: UserRepository | None = None,
) -> None:
    """Обработка /start: регистрация нового пользователя или приветствие существующего."""
    await state.clear()
    telegram_id = message.from_user.id
    full_name = message.from_user.full_name or "Неизвестный"

    # Если current_user уже передан middleware, используем его
    if current_user is not None:
        user = current_user
    elif user_repo is not None:
        user = await user_repo.get_by_telegram_id(telegram_id)
    else:
        async with async_session_maker() as session:
            repo = UserRepository(session)
            user = await repo.get_by_telegram_id(telegram_id)

    if user is None:
        is_admin = telegram_id in settings.admin_ids_list
        role = UserRole.ADMIN if is_admin else UserRole.WORKER
        is_approved = True if is_admin else False

        if user_repo is not None:
            new_user = await user_repo.create(
                telegram_id=telegram_id,
                full_name=full_name,
                phone=None,
                role=role.value,
                is_active=True,
                is_approved=is_approved,
            )
            await user_repo.session.commit()
            new_user_id = new_user.id
        else:
            async with async_session_maker() as session:
                repo = UserRepository(session)
                new_user = await repo.create(
                    telegram_id=telegram_id,
                    full_name=full_name,
                    phone=None,
                    role=role.value,
                    is_active=True,
                    is_approved=is_approved,
                )
                await session.commit()
                new_user_id = new_user.id

        if is_admin:
            await message.answer(
                f"Добро пожаловать, {full_name}! Вы зарегистрированы как администратор.\n"
                f"Используйте /panel для входа в веб-панель.\n"
                f"Доступные команды: /start, /panel, /admin",
                reply_markup=admin_menu_keyboard(),
            )
        else:
            await message.answer(
                f"Добро пожаловать, {full_name}! Вы зарегистрированы как сотрудник.\n"
                f"Ваша учётная запись ожидает подтверждения менеджером.\n"
                f"Отправьте свой номер телефона, нажав на кнопку ниже:",
                reply_markup=_phone_request_keyboard(),
            )
            await _notify_managers_registration(message.bot, new_user_id, full_name, telegram_id)

    else:
        if not user.is_active:
            await message.answer("Вы заблокированы. Обратитесь к администратору.")
            return

        role_text = {
            "worker": "Сотрудник",
            "manager": "Менеджер",
            "admin": "Администратор",
        }.get(str(user.role), user.role)

        status = "✅ Активен" if user.is_active else "❌ Заблокирован"
        approved = "✅ Подтверждён" if user.is_approved else "⏳ Ожидает подтверждения"

        kb = role_menu_keyboard(user)

        await message.answer(
            f"Вы уже зарегистрированы.\n"
            f"Роль: {role_text}\n"
            f"Статус: {status}\n"
            f"Подтверждение: {approved}\n\n"
            f"Используйте меню для работы со сменами.",
            reply_markup=kb,
        )


@router.message(F.text == HOME_BUTTON)
async def cmd_home(message: Message, state: FSMContext, current_user: User | None) -> None:
    """Сброс текущего шага и возврат в главное меню."""
    await state.clear()
    if current_user is None:
        await message.answer("Сначала зарегистрируйтесь через /start")
        return
    await message.answer("Главное меню:", reply_markup=role_menu_keyboard(current_user))


def _phone_request_keyboard():
    from aiogram.utils.keyboard import ReplyKeyboardBuilder

    builder = ReplyKeyboardBuilder()
    builder.button(text="📱 Отправить телефон", request_contact=True)
    builder.button(text="❌ Пропустить")
    builder.adjust(1)
    return builder.as_markup(resize_keyboard=True, one_time_keyboard=True)


async def _notify_managers_registration(bot, user_id: int, full_name: str, telegram_id: int) -> None:
    """Уведомить менеджеров о новой регистрации с кнопками подтверждения."""
    manager_ids = settings.admin_ids_list

    for mgr_id in manager_ids:
        try:
            await bot.send_message(
                mgr_id,
                f"📝 Новая регистрация\n"
                f"Сотрудник: {full_name}\n"
                f"Telegram ID: {telegram_id}\n"
                f"Требуется подтверждение.",
                reply_markup=_registration_keyboard(user_id),
            )
        except Exception:
            pass


@router.message(F.contact)
async def process_phone_contact(message: Message, current_user: User | None) -> None:
    """Получение номера телефона через контакт."""
    if current_user is None:
        await message.answer("Сначала зарегистрируйтесь через /start")
        return
    if current_user.phone is not None:
        await message.answer("Телефон уже указан.")
        return

    phone = message.contact.phone_number

    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        await user_repo.set_active(current_user.id, True)
        user = await user_repo.get_by_id(current_user.id)
        if user:
            user.phone = phone
            await session.commit()

    await message.answer(
        "Спасибо! Номер телефона сохранён.",
        reply_markup=main_menu_keyboard(),
    )


@router.message(F.text == "❌ Пропустить")
async def skip_phone(message: Message, current_user: User | None) -> None:
    """Пропуск ввода телефона."""
    if current_user is None:
        return
    await message.answer(
        "Телефон не указан. Вы можете добавить его позже.",
        reply_markup=main_menu_keyboard(),
    )


@router.callback_query(F.data.startswith("reg:confirm:"))
async def reg_confirm(callback: CallbackQuery) -> None:
    """Подтвердить регистрацию пользователя."""
    target_user_id = int(callback.data.split(":")[2])

    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        user = await user_repo.get_by_id(target_user_id)
        if user is None:
            await callback.answer("Пользователь не найден.", show_alert=True)
            return
        await user_repo.set_approved(target_user_id, True)
        await session.commit()

    await callback.message.edit_text(f"✅ Пользователь {user.full_name} подтверждён.")
    await callback.answer()

    # Уведомляем самого пользователя
    from aiogram import Bot

    from app.core.config import settings

    bot = Bot(token=settings.BOT_TOKEN)
    try:
        await bot.send_message(
            user.telegram_id,
            "✅ Ваша учётная запись подтверждена менеджером. Теперь вы можете пользоваться ботом.",
        )
    except Exception:
        pass
    finally:
        await bot.session.close()


@router.callback_query(F.data.startswith("reg:reject:"))
async def reg_reject(callback: CallbackQuery) -> None:
    """Отклонить регистрацию пользователя."""
    target_user_id = int(callback.data.split(":")[2])

    async with async_session_maker() as session:
        user_repo = UserRepository(session)
        user = await user_repo.get_by_id(target_user_id)
        if user is None:
            await callback.answer("Пользователь не найден.", show_alert=True)
            return
        await user_repo.set_active(target_user_id, False)
        await session.commit()

    await callback.message.edit_text(f"❌ Регистрация пользователя {user.full_name} отклонена.")
    await callback.answer()

    from aiogram import Bot

    from app.core.config import settings

    bot = Bot(token=settings.BOT_TOKEN)
    try:
        await bot.send_message(
            user.telegram_id,
            "❌ Ваша регистрация отклонена менеджером. Обратитесь к администратору.",
        )
    except Exception:
        pass
    finally:
        await bot.session.close()
