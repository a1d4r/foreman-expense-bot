"""Handlers for viewing and selecting projects: /objects and inline selection."""

import uuid

from decimal import Decimal, InvalidOperation

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from dishka import FromDishka
from loguru import logger

from foreman_expense_bot.bot.keyboards.inline import ProjectCallback, get_project_list_keyboard
from foreman_expense_bot.bot.keyboards.main_menu import BTN_OBJECTS
from foreman_expense_bot.models.project import Project
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.services.sheets.client import SheetsClient
from foreman_expense_bot.types import ProjectId

router = Router(name="objects")


# ------------------------------------------------------------------
# /objects and "🏗 Объекты" button — list active projects
# ------------------------------------------------------------------


@router.message(Command("objects"))
@router.message(F.text == BTN_OBJECTS)
async def objects_handler(message: Message, project_repo: FromDishka[ProjectRepo]) -> None:
    """Show active projects as inline buttons for selection."""
    projects = await project_repo.list_active()

    if not projects:
        await message.answer("Объектов пока нет. Создайте первый — /new")
        return

    await message.answer("Выберите объект:", reply_markup=get_project_list_keyboard(projects))


# ------------------------------------------------------------------
# Inline callback — select a project (shows full info + balance)
# ------------------------------------------------------------------


@router.callback_query(ProjectCallback.filter(F.action == "select"))
async def select_project_callback(
    callback: CallbackQuery,
    callback_data: ProjectCallback,
    state: FSMContext,
    project_repo: FromDishka[ProjectRepo],
    sheets_client: FromDishka[SheetsClient],
) -> None:
    """Set selected project as active and show its details with balance."""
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

    text = await _build_project_info(project, sheets_client)
    await callback.message.edit_text(text)  # type: ignore[union-attr]


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


async def _build_project_info(project: Project, sheets_client: SheetsClient) -> str:
    """Build a detailed info message for the selected project."""
    lines = [
        f"✅ Активный объект: <b>{project.address}</b>",
        "",
        f"👤 Заказчик: {project.client_name or '—'}",
        f'📊 <a href="{project.spreadsheet_url}">Открыть таблицу</a>',
    ]

    balance_lines = await _read_balance(sheets_client, project.spreadsheet_id)
    if balance_lines:
        lines.append("")
        lines.extend(balance_lines)

    lines.extend(("", "Отправьте текст или фото чека для записи расхода."))

    return "\n".join(lines)


def _format_amount(raw: object) -> str:
    """Format a raw Sheets cell value as a ruble amount."""
    if not raw:
        return "0 ₽"
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        return "0 ₽"
    if value == value.to_integral_value():
        return f"{int(value)} ₽"
    return f"{value:.2f} ₽"


async def _read_balance(sheets_client: SheetsClient, spreadsheet_id: str | None) -> list[str]:
    """Read summary sheet (B3:B5) and return formatted balance lines."""
    if not spreadsheet_id:
        return []

    try:
        values = await sheets_client.get_values(spreadsheet_id, "Сводка!B3:B5")
    except Exception:  # noqa: BLE001
        logger.warning("Failed to read balance from Sheets for {}", spreadsheet_id)
        return ["⚠️ Не удалось загрузить баланс"]

    transferred = values[0][0] if len(values) > 0 and len(values[0]) > 0 else None
    spent = values[1][0] if len(values) > 1 and len(values[1]) > 0 else None
    balance = values[2][0] if len(values) > 2 and len(values[2]) > 0 else None

    return [
        f"💰 Переведено: {_format_amount(transferred)}",
        f"🧾 Потрачено: {_format_amount(spent)}",
        f"📈 Остаток: {_format_amount(balance)}",
    ]
