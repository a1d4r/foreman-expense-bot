"""Handler for /start command."""

import uuid

from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from dishka import FromDishka

from foreman_expense_bot.bot.handlers.utils import clear_fsm_keep_project
from foreman_expense_bot.bot.keyboards.main_menu import get_main_menu
from foreman_expense_bot.bot.middlewares.auth import UserRole
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.types import ProjectId

router = Router(name="start")


@router.message(CommandStart())
async def start_handler(
    message: Message, state: FSMContext, user_role: UserRole, project_repo: FromDishka[ProjectRepo]
) -> None:
    """Greet the user and show the main menu."""
    await clear_fsm_keep_project(state)
    first_name = message.from_user.first_name if message.from_user else ""

    if user_role == UserRole.foreman:
        text = await _foreman_greeting(first_name, state, project_repo)
    else:
        text = await _helper_greeting(first_name, state, project_repo)

    await message.answer(text, reply_markup=get_main_menu(user_role))


async def _foreman_greeting(first_name: str, state: FSMContext, project_repo: ProjectRepo) -> str:
    lines = [f"Привет, {first_name}! Я помогу вести учёт расходов."]

    active_line = await _active_project_line(state, project_repo)
    if active_line:
        lines.extend((active_line, "Отправьте текст или фото чека для записи расхода."))
    else:
        projects = await project_repo.list_active()
        if not projects:
            lines.append("У вас ещё нет объектов. Создайте первый — /new")
        else:
            lines.append("Выберите объект — /objects")

    return "\n\n".join(lines)


async def _helper_greeting(first_name: str, state: FSMContext, project_repo: ProjectRepo) -> str:
    lines = [f"Привет, {first_name}! Вы подключены как помощник."]

    active_line = await _active_project_line(state, project_repo)
    if active_line:
        lines.extend((active_line, "Отправьте текст или фото чека для записи расхода."))
    else:
        projects = await project_repo.list_active()
        if projects:
            lines.append("Выберите объект — /objects")

    return "\n\n".join(lines)


async def _active_project_line(state: FSMContext, project_repo: ProjectRepo) -> str | None:
    data = await state.get_data()
    raw_id = data.get("active_project_id")
    if raw_id is None:
        return None

    try:
        project_id = ProjectId(uuid.UUID(raw_id))
    except ValueError:
        await state.update_data(active_project_id=None)
        return None

    project = await project_repo.get_by_id(project_id)
    if project is None:
        await state.update_data(active_project_id=None)
        return None

    return f"Активный объект: <b>{project.address}</b>"
