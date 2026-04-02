"""Handler for /balance — show financial summary of the active project."""

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from dishka import FromDishka
from loguru import logger

from foreman_expense_bot.bot.handlers.utils import (
    clear_fsm_keep_project,
    format_amount,
    resolve_active_project,
)
from foreman_expense_bot.bot.keyboards.main_menu import BTN_BALANCE, get_main_menu
from foreman_expense_bot.bot.middlewares.auth import UserRole
from foreman_expense_bot.models.project import Project
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.services.balance_service import BalanceService, ProjectBalance
from foreman_expense_bot.services.google_errors import GoogleAPIError

router = Router(name="balance")


@router.message(Command("balance"))
@router.message(F.text == BTN_BALANCE)
async def balance_handler(
    message: Message,
    state: FSMContext,
    project_repo: FromDishka[ProjectRepo],
    balance_service: FromDishka[BalanceService],
    user_role: UserRole,
) -> None:
    """Show financial summary for the active project."""
    await clear_fsm_keep_project(state)

    project = await resolve_active_project(message, state, project_repo, user_role)
    if project is None:
        return

    try:
        bal = await balance_service.get_balance(spreadsheet_id=project.spreadsheet_id)
    except GoogleAPIError:
        logger.exception(
            "Failed to read balance from Sheets", spreadsheet_id=project.spreadsheet_id
        )
        lines = [f"📊 <b>Баланс: {project.address}</b>", "", "⚠️ Не удалось загрузить баланс"]
        await message.answer("\n".join(lines), reply_markup=get_main_menu(user_role))
        return

    text = _format_balance(project, bal)
    await message.answer(text, reply_markup=get_main_menu(user_role))


def _format_balance(project: Project, bal: ProjectBalance) -> str:
    """Format balance data as a Telegram message."""
    lines = [f"📊 <b>Баланс: {project.address}</b>"]
    if project.client_name:
        lines.append(f"👤 Заказчик: {project.client_name}")
    lines.append(f'📎 <a href="{project.spreadsheet_url}">Таблица</a>')

    lines.extend((
        "",
        f"💰 Переведено: {format_amount(bal.transferred)}",
        f"🧾 Потрачено: {format_amount(bal.spent)}",
        f"📈 Остаток: {format_amount(bal.balance)}",
    ))

    lines.extend(("", "📋 По категориям:"))
    lines.extend(
        f"  {cat.category}: {format_amount(cat.amount)} ({_format_percent(cat.percent)})"
        for cat in bal.categories
    )

    return "\n".join(lines)


def _format_percent(value: float) -> str:
    """Format a percentage value."""
    if value == int(value):
        return f"{int(value)}%"
    return f"{value:.1f}%"
