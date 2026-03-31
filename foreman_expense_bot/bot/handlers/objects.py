"""Handlers for viewing and selecting projects: /objects and inline selection."""

import uuid

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from dishka import FromDishka

from foreman_expense_bot.bot.handlers.utils import clear_fsm_keep_project
from foreman_expense_bot.bot.keyboards.inline import (
    CreateProjectCallback,
    ProjectCallback,
    get_project_list_keyboard,
)
from foreman_expense_bot.bot.keyboards.main_menu import BTN_OBJECTS
from foreman_expense_bot.bot.middlewares.auth import UserRole
from foreman_expense_bot.bot.states.project import CreateProjectStates
from foreman_expense_bot.models.project import Project
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.types import ProjectId

router = Router(name="objects")


# ------------------------------------------------------------------
# /objects and "🏗 Объекты" button — list active projects
# ------------------------------------------------------------------


@router.message(Command("objects"))
@router.message(F.text == BTN_OBJECTS)
async def objects_handler(
    message: Message, project_repo: FromDishka[ProjectRepo], user_role: UserRole
) -> None:
    """Show active projects as inline buttons for selection."""
    projects = await project_repo.list_active()

    if not projects:
        if user_role == UserRole.foreman:
            await message.answer("Объектов пока нет. Создайте первый — /new")
        else:
            await message.answer("Объектов пока нет.")
        return

    is_foreman = user_role == UserRole.foreman
    await message.answer(
        "Выберите объект:",
        reply_markup=get_project_list_keyboard(projects, show_new_button=is_foreman),
    )


# ------------------------------------------------------------------
# Inline callback — select a project (shows full info + balance)
# ------------------------------------------------------------------


@router.callback_query(ProjectCallback.filter(F.action == "select"))
async def select_project_callback(
    callback: CallbackQuery,
    callback_data: ProjectCallback,
    state: FSMContext,
    project_repo: FromDishka[ProjectRepo],
) -> None:
    """Set selected project as active and show its details."""
    await callback.answer()

    try:
        project_id = ProjectId(uuid.UUID(callback_data.id))
    except ValueError:
        await callback.message.edit_text("Некорректный идентификатор объекта.")  # type: ignore[union-attr]
        return

    project = await project_repo.get_by_id(project_id)
    if project is None:
        await callback.message.edit_text("Объект не найден. Возможно, он был архивирован.")  # type: ignore[union-attr]
        return

    await state.update_data(active_project_id=str(project.id))

    text = _build_project_info(project)
    await callback.message.edit_text(text)  # type: ignore[union-attr]


# ------------------------------------------------------------------
# Inline callback — create new project (foreman only)
# ------------------------------------------------------------------


@router.callback_query(CreateProjectCallback.filter(F.action == "new"))
async def create_project_callback(
    callback: CallbackQuery, state: FSMContext, user_role: UserRole
) -> None:
    """Start the project creation FSM flow from inline keyboard."""
    await callback.answer()

    if user_role != UserRole.foreman:
        await callback.message.edit_text("Эта функция доступна только прорабу.")  # type: ignore[union-attr]
        return

    await clear_fsm_keep_project(state)
    await state.set_state(CreateProjectStates.waiting_address)
    await callback.message.edit_text("Введите адрес объекта:")  # type: ignore[union-attr]


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


def _build_project_info(project: Project) -> str:
    """Build a brief info message for the selected project."""
    lines = [f"✅ Активный объект: <b>{project.address}</b>"]
    if project.client_name:
        lines.append(f"👤 Заказчик: {project.client_name}")
    lines.extend(("", "Отправьте текст или фото чека для записи расхода."))
    return "\n".join(lines)
