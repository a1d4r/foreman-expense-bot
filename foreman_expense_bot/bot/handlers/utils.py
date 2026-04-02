"""Shared utilities for bot handlers."""

import uuid

from decimal import Decimal, InvalidOperation

from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from loguru import logger

from foreman_expense_bot.bot.keyboards.inline import get_project_list_keyboard
from foreman_expense_bot.bot.keyboards.main_menu import MENU_BUTTONS, get_main_menu
from foreman_expense_bot.bot.middlewares.auth import UserRole
from foreman_expense_bot.models.project import Project
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.types import ProjectId


async def clear_fsm_keep_project(state: FSMContext) -> None:
    """Clear FSM state/data but preserve ``active_project_id``."""
    data = await state.get_data()
    active_project_id = data.get("active_project_id")
    await state.clear()
    if active_project_id is not None:
        await state.update_data(active_project_id=active_project_id)


def is_fsm_interrupt(text: str | None) -> bool:
    """Check if the message text is a menu button or command that should cancel an FSM flow."""
    return bool(text and (text in MENU_BUTTONS or text.startswith("/")))


async def resolve_active_project(
    message: Message, state: FSMContext, project_repo: ProjectRepo, user_role: UserRole
) -> Project | None:
    """Resolve the active project from FSM data. Returns None and replies on failure."""
    data = await state.get_data()
    active_project_id = data.get("active_project_id")
    if not active_project_id:
        await _suggest_project_selection(message, project_repo, user_role)
        return None

    try:
        project_id = ProjectId(uuid.UUID(active_project_id))
    except ValueError:
        logger.warning("Invalid active_project_id in FSM: {!r}", active_project_id)
        await _suggest_project_selection(message, project_repo, user_role)
        return None

    project = await project_repo.get_by_id(project_id)
    if project is None:
        logger.warning("Active project not found in DB: {}", active_project_id)
        await _suggest_project_selection(message, project_repo, user_role)
    return project


async def _suggest_project_selection(
    message: Message, project_repo: ProjectRepo, user_role: UserRole
) -> None:
    """Show available projects as inline keyboard, or suggest /new if none exist."""
    projects = await project_repo.list_active()
    is_foreman = user_role == UserRole.foreman
    if projects:
        await message.answer(
            "Сначала выберите объект:",
            reply_markup=get_project_list_keyboard(projects, show_new_button=is_foreman),
        )
    elif is_foreman:
        await message.answer(
            "Нет активных объектов. Создайте первый: /new", reply_markup=get_main_menu(user_role)
        )
    else:
        await message.answer("Нет активных объектов.", reply_markup=get_main_menu(user_role))


async def resolve_project_from_callback(
    callback: CallbackQuery,
    callback_id: str,
    project_repo: ProjectRepo,
    *,
    not_found_message: str = "Объект не найден.",
) -> Project | None:
    """Parse project UUID from callback data and fetch from DB.

    Returns the project or None (with an error message sent to the user).
    """
    try:
        project_id = ProjectId(uuid.UUID(callback_id))
    except ValueError:
        await callback.message.edit_text("Некорректный идентификатор объекта.")  # type: ignore[union-attr]
        return None

    project = await project_repo.get_by_id(project_id)
    if project is None:
        await callback.message.edit_text(not_found_message)  # type: ignore[union-attr]
        return None
    return project


def parse_positive_amount(text: str) -> float | None:
    """Parse a positive numeric amount from user input. Returns None on failure."""
    raw = text.replace(" ", "").replace(",", ".")
    try:
        amount = float(raw)
    except ValueError:
        return None
    return amount if amount > 0 else None


def format_amount(raw: object) -> str:
    """Format a value as a ruble amount string.

    Handles int, float, str, and Decimal inputs.
    Returns "0 ₽" for empty/unparseable values.
    """
    if raw is None or not str(raw):
        return "0 ₽"
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        return "0 ₽"
    if value == value.to_integral_value():
        return f"{int(value)} ₽"
    return f"{value:.2f} ₽"
