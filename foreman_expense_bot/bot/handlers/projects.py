"""Handlers for project management: /new command with FSM flow."""

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from dishka import FromDishka
from email_validator import EmailNotValidError, validate_email
from loguru import logger

from foreman_expense_bot.bot.handlers.utils import clear_fsm_keep_project, is_fsm_interrupt
from foreman_expense_bot.bot.keyboards.inline import ConfirmCallback, get_skip_keyboard
from foreman_expense_bot.bot.keyboards.main_menu import get_main_menu
from foreman_expense_bot.bot.middlewares.auth import UserRole
from foreman_expense_bot.bot.states.project import CreateProjectStates
from foreman_expense_bot.services.google_errors import GoogleAPIError
from foreman_expense_bot.services.project_service import ProjectService

router = Router(name="projects")


# ------------------------------------------------------------------
# /new — start project creation (foreman only)
# ------------------------------------------------------------------


@router.message(Command("new"))
async def new_project_handler(message: Message, state: FSMContext, user_role: UserRole) -> None:
    """Start the project creation flow."""
    if user_role != UserRole.foreman:
        await message.answer("Эта команда доступна только прорабу.")
        return

    await clear_fsm_keep_project(state)
    await state.set_state(CreateProjectStates.waiting_address)
    await message.answer("Введите адрес объекта:")


# ------------------------------------------------------------------
# Step 1: address (required)
# ------------------------------------------------------------------


@router.message(CreateProjectStates.waiting_address, F.text)
async def address_entered(message: Message, state: FSMContext, user_role: UserRole) -> None:
    """Save address, ask for client name."""
    if is_fsm_interrupt(message.text):
        await clear_fsm_keep_project(state)
        await message.answer("Создание объекта отменено.", reply_markup=get_main_menu(user_role))
        return
    await state.update_data(address=message.text)
    await state.set_state(CreateProjectStates.waiting_client_name)
    await message.answer(
        "Введите имя заказчика (или нажмите «Пропустить»):", reply_markup=get_skip_keyboard()
    )


# ------------------------------------------------------------------
# Step 2: client name (optional)
# ------------------------------------------------------------------


@router.message(CreateProjectStates.waiting_client_name, F.text)
async def client_name_entered(message: Message, state: FSMContext, user_role: UserRole) -> None:
    """Save client name, ask for email."""
    if is_fsm_interrupt(message.text):
        await clear_fsm_keep_project(state)
        await message.answer("Создание объекта отменено.", reply_markup=get_main_menu(user_role))
        return
    await state.update_data(client_name=message.text)
    await state.set_state(CreateProjectStates.waiting_client_email)
    await message.answer(
        "Введите email заказчика для доступа к таблице (или нажмите «Пропустить»):",
        reply_markup=get_skip_keyboard(),
    )


@router.callback_query(
    CreateProjectStates.waiting_client_name, ConfirmCallback.filter(F.action == "skip")
)
async def client_name_skipped(callback: CallbackQuery, state: FSMContext) -> None:
    """Skip client name, ask for email."""
    await callback.answer()
    await state.set_state(CreateProjectStates.waiting_client_email)
    await callback.message.edit_text(  # type: ignore[union-attr]
        "Введите email заказчика для доступа к таблице (или нажмите «Пропустить»):",
        reply_markup=get_skip_keyboard(),
    )


# ------------------------------------------------------------------
# Step 3: client email (optional) → create project
# ------------------------------------------------------------------


@router.message(CreateProjectStates.waiting_client_email, F.text)
async def client_email_entered(
    message: Message,
    state: FSMContext,
    project_service: FromDishka[ProjectService],
    user_role: UserRole,
) -> None:
    """Save client email and create the project."""
    if is_fsm_interrupt(message.text):
        await clear_fsm_keep_project(state)
        await message.answer("Создание объекта отменено.", reply_markup=get_main_menu(user_role))
        return
    try:
        info = validate_email((message.text or "").strip(), check_deliverability=False)
    except EmailNotValidError:
        await message.answer("Некорректный email. Попробуйте ещё раз или нажмите «Пропустить»:")
        return
    await state.update_data(client_email=info.normalized)
    await _create_project(message, state, project_service, user_role)


@router.callback_query(
    CreateProjectStates.waiting_client_email, ConfirmCallback.filter(F.action == "skip")
)
async def client_email_skipped(
    callback: CallbackQuery,
    state: FSMContext,
    project_service: FromDishka[ProjectService],
    user_role: UserRole,
) -> None:
    """Skip client email and create the project."""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)  # type: ignore[union-attr]
    await _create_project(callback.message, state, project_service, user_role)  # type: ignore[arg-type]


# ------------------------------------------------------------------
# Shared helpers
# ------------------------------------------------------------------


async def _create_project(
    message: Message, state: FSMContext, project_service: ProjectService, user_role: UserRole
) -> None:
    """Call ProjectService, set active project, notify user."""
    data = await state.get_data()

    await message.answer("Создаю объект… ⏳")

    try:
        project = await project_service.create_project(
            address=data["address"],
            client_name=data.get("client_name"),
            client_email=data.get("client_email"),
        )
    except GoogleAPIError:
        logger.exception("Failed to create project")
        await clear_fsm_keep_project(state)
        await message.answer(
            "Не удалось создать объект. Попробуйте позже или повторите /new",
            reply_markup=get_main_menu(user_role),
        )
        return

    await clear_fsm_keep_project(state)
    await state.update_data(active_project_id=str(project.id))

    lines = [
        f"Объект <b>{project.address}</b> создан!",
        f'📊 <a href="{project.spreadsheet_url}">Таблица</a>',
    ]
    if project.client_email:
        lines.append(f"Доступ выдан: {project.client_email}")

    await message.answer("\n".join(lines), reply_markup=get_main_menu(user_role))
