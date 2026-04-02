"""Handlers for viewing, selecting, and archiving projects."""

from typing import TYPE_CHECKING

import uuid

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from dishka import FromDishka
from sqlalchemy.exc import NoResultFound

from foreman_expense_bot.bot.handlers.utils import (
    clear_fsm_keep_project,
    resolve_project_from_callback,
)
from foreman_expense_bot.bot.keyboards.inline import (
    ArchiveActionCallback,
    ConfirmCallback,
    CreateProjectCallback,
    ProjectCallback,
    get_archive_action_keyboard,
    get_confirm_keyboard,
    get_project_list_keyboard,
)
from foreman_expense_bot.bot.keyboards.main_menu import BTN_ARCHIVE, BTN_OBJECTS
from foreman_expense_bot.bot.middlewares.auth import UserRole
from foreman_expense_bot.bot.states.project import ArchiveProjectStates, CreateProjectStates
from foreman_expense_bot.models.project import Project, ProjectStatus
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.types import ProjectId

if TYPE_CHECKING:
    from collections.abc import Sequence

router = Router(name="objects")


# ------------------------------------------------------------------
# /objects and "🏗 Объекты" button — list active projects
# ------------------------------------------------------------------


@router.message(Command("objects"))
@router.message(F.text == BTN_OBJECTS)
async def objects_handler(
    message: Message, state: FSMContext, project_repo: FromDishka[ProjectRepo], user_role: UserRole
) -> None:
    """Show active projects as inline buttons for selection."""
    await clear_fsm_keep_project(state)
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

    project = await resolve_project_from_callback(
        callback,
        callback_data.id,
        project_repo,
        not_found_message="Объект не найден. Возможно, он был архивирован.",
    )
    if project is None:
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


def _get_archive_projects_content(projects: Sequence[Project]) -> tuple[str, InlineKeyboardMarkup]:
    """Build text and keyboard for archive project selection.

    Returns (text, keyboard) to be used by both message and callback handlers.
    """
    if not projects:
        return "Нет активных объектов для архивации.", get_archive_action_keyboard()
    return (
        "Выберите объект для архивации:",
        get_project_list_keyboard(projects, action="archive"),
    )


# ------------------------------------------------------------------
# /archive — archive a project (foreman only)
# ------------------------------------------------------------------


@router.message(Command("archive"))
async def archive_handler(
    message: Message, state: FSMContext, project_repo: FromDishka[ProjectRepo], user_role: UserRole
) -> None:
    """Show active projects for archiving (foreman only)."""
    if user_role != UserRole.foreman:
        await message.answer("Эта функция доступна только прорабу.")
        return

    await clear_fsm_keep_project(state)
    projects = await project_repo.list_active()
    text, keyboard = _get_archive_projects_content(projects)
    await message.answer(text, reply_markup=keyboard)


@router.callback_query(ProjectCallback.filter(F.action == "archive"))
async def archive_project_callback(
    callback: CallbackQuery,
    callback_data: ProjectCallback,
    state: FSMContext,
    project_repo: FromDishka[ProjectRepo],
    user_role: UserRole,
) -> None:
    """Ask for confirmation before archiving a project."""
    await callback.answer()

    if user_role != UserRole.foreman:
        await callback.message.edit_text("Эта функция доступна только прорабу.")  # type: ignore[union-attr]
        return

    project = await resolve_project_from_callback(
        callback,
        callback_data.id,
        project_repo,
        not_found_message="Объект не найден. Возможно, он уже был архивирован.",
    )
    if project is None:
        return

    await state.update_data(pending_archive_project_id=str(project.id))
    await state.set_state(ArchiveProjectStates.waiting_confirmation)
    await callback.message.edit_text(  # type: ignore[union-attr]
        f"Архивировать объект «{project.address}»?", reply_markup=get_confirm_keyboard()
    )


@router.callback_query(
    ArchiveProjectStates.waiting_confirmation, ConfirmCallback.filter(F.action == "yes")
)
async def confirm_archive(
    callback: CallbackQuery,
    state: FSMContext,
    project_repo: FromDishka[ProjectRepo],
    user_role: UserRole,
) -> None:
    """Archive the project after confirmation."""
    await callback.answer()

    if user_role != UserRole.foreman:
        await clear_fsm_keep_project(state)
        await callback.message.edit_text("Эта функция доступна только прорабу.")  # type: ignore[union-attr]
        return

    data = await state.get_data()
    pending_id = data.get("pending_archive_project_id")
    active_id = data.get("active_project_id")

    if not pending_id:
        await clear_fsm_keep_project(state)
        await callback.message.edit_text("Ошибка: объект для архивации не найден.")  # type: ignore[union-attr]
        return

    try:
        project = await project_repo.archive(ProjectId(uuid.UUID(pending_id)))
    except NoResultFound:
        await clear_fsm_keep_project(state)
        await callback.message.edit_text(  # type: ignore[union-attr]
            "Объект не найден. Возможно, он уже был архивирован."
        )
        return

    # Clear FSM state; preserve active_project_id only if it wasn't archived
    await state.clear()
    if active_id and active_id != pending_id:
        await state.update_data(active_project_id=active_id)

    await callback.message.edit_text(  # type: ignore[union-attr]
        f"Объект «{project.address}» архивирован."
    )


@router.callback_query(
    ArchiveProjectStates.waiting_confirmation, ConfirmCallback.filter(F.action == "no")
)
async def cancel_archive(callback: CallbackQuery, state: FSMContext) -> None:
    """Cancel the archive operation."""
    await callback.answer()
    await clear_fsm_keep_project(state)
    await callback.message.edit_text("Архивация отменена.")  # type: ignore[union-attr]


# ------------------------------------------------------------------
# /archived and "📦 Архив" button — list archived projects (foreman only)
# ------------------------------------------------------------------


@router.message(Command("archived"))
@router.message(F.text == BTN_ARCHIVE)
async def archived_handler(
    message: Message, state: FSMContext, project_repo: FromDishka[ProjectRepo], user_role: UserRole
) -> None:
    """Show archived projects with 'archive a project' button (foreman only)."""
    if user_role != UserRole.foreman:
        await message.answer("Эта функция доступна только прорабу.")
        return

    await clear_fsm_keep_project(state)
    projects = await project_repo.get_by_status(ProjectStatus.archived)

    if not projects:
        await message.answer("Нет архивных объектов.", reply_markup=get_archive_action_keyboard())
        return

    lines = ["📦 <b>Архивные объекты:</b>", ""]
    for p in projects:
        line = f"• {p.address}"
        if p.client_name:
            line += f" ({p.client_name})"
        lines.append(line)
    await message.answer("\n".join(lines), reply_markup=get_archive_action_keyboard())


@router.callback_query(ArchiveActionCallback.filter(F.action == "start"))
async def start_archive_callback(
    callback: CallbackQuery, project_repo: FromDishka[ProjectRepo], user_role: UserRole
) -> None:
    """Start the archive flow from the archive list screen."""
    await callback.answer()

    if user_role != UserRole.foreman:
        await callback.message.edit_text("Эта функция доступна только прорабу.")  # type: ignore[union-attr]
        return

    projects = await project_repo.list_active()
    text, keyboard = _get_archive_projects_content(projects)
    await callback.message.edit_text(text, reply_markup=keyboard)  # type: ignore[union-attr]
