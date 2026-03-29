"""Handlers for recording expenses: text message parsing, amount clarification, confirmation."""

from typing import Any

import uuid

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from dishka import FromDishka
from loguru import logger

from foreman_expense_bot.bot.handlers.utils import clear_fsm_keep_project, format_amount
from foreman_expense_bot.bot.keyboards.inline import ConfirmCallback, get_confirm_keyboard
from foreman_expense_bot.bot.keyboards.main_menu import (
    BTN_BALANCE,
    BTN_EXPENSE,
    BTN_OBJECTS,
    BTN_TRANSFER,
    get_main_menu,
)
from foreman_expense_bot.bot.states.expense import ExpenseStates
from foreman_expense_bot.models.project import Project
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.services.expense_service import ExpenseService
from foreman_expense_bot.services.llm.agents import text_expense_agent
from foreman_expense_bot.services.llm.model_factory import LLMModels
from foreman_expense_bot.services.llm.schemas import TextExpenseResult
from foreman_expense_bot.types import ProjectId

router = Router(name="expenses")

MENU_BUTTONS = frozenset({BTN_EXPENSE, BTN_TRANSFER, BTN_BALANCE, BTN_OBJECTS})


def _build_confirmation_text(
    description: str, amount: float, category: str, address: str, notes: str
) -> str:
    lines = [
        "Расход распознан:",
        "",
        f"<b>Описание:</b> {description}",
        f"<b>Сумма:</b> {format_amount(amount)}",
        f"<b>Категория:</b> {category}",
        f"<b>Объект:</b> {address}",
    ]
    if notes:
        lines.append(f"<b>Примечание:</b> {notes}")
    lines.extend(("", "Записать?"))
    return "\n".join(lines)


# ------------------------------------------------------------------
# "🧾 Расход" button — clear stale state + hint
# ------------------------------------------------------------------


@router.message(F.text == BTN_EXPENSE)
async def expense_button_handler(message: Message, state: FSMContext) -> None:
    """Clear any stale FSM state and show a hint."""
    await clear_fsm_keep_project(state)
    await message.answer("Опишите расход текстом, например:\n<i>ламинат 85000</i>")


# ------------------------------------------------------------------
# Amount clarification (waiting_amount state) — BEFORE catch-all
# ------------------------------------------------------------------


@router.message(ExpenseStates.waiting_amount, F.text)
async def handle_amount_input(message: Message, state: FSMContext) -> None:
    """Receive the amount when LLM couldn't parse it from the original text."""
    text = (message.text or "").strip()
    if text in MENU_BUTTONS:
        await clear_fsm_keep_project(state)
        await message.answer("Ввод расхода отменён.", reply_markup=get_main_menu())
        return

    raw = text.replace(" ", "").replace(",", ".")
    try:
        amount = float(raw)
        if amount <= 0:
            raise ValueError  # noqa: TRY301
    except ValueError:
        await message.answer("Введите корректную сумму (число больше 0):")
        return

    data = await state.get_data()
    await state.update_data(expense_amount=amount)
    await state.set_state(ExpenseStates.waiting_confirmation)

    await message.answer(
        _build_confirmation_text(
            data["expense_description"],
            amount,
            data["expense_category"],
            data["expense_project_address"],
            data.get("expense_notes", ""),
        ),
        reply_markup=get_confirm_keyboard(),
    )


# ------------------------------------------------------------------
# Confirmation / cancellation — BEFORE catch-all
# ------------------------------------------------------------------


@router.callback_query(
    ExpenseStates.waiting_confirmation, ConfirmCallback.filter(F.action == "yes")
)
async def handle_expense_confirm(
    callback: CallbackQuery, state: FSMContext, expense_service: FromDishka[ExpenseService]
) -> None:
    """Confirm and write the expense to Google Sheets."""
    await callback.answer()
    data = await state.get_data()

    parsed = TextExpenseResult(
        description=data["expense_description"],
        amount=data["expense_amount"],
        category=data["expense_category"],
        notes=data.get("expense_notes", ""),
    )
    recorder_name = callback.from_user.full_name

    await callback.message.edit_reply_markup(reply_markup=None)  # type: ignore[union-attr]

    try:
        await expense_service.record_text_expense(
            spreadsheet_id=data["expense_spreadsheet_id"],
            result=parsed,
            recorder_name=recorder_name,
        )
    except Exception:  # noqa: BLE001
        logger.exception("Failed to write expense to Sheets")
        await clear_fsm_keep_project(state)
        await callback.message.answer(  # type: ignore[union-attr]
            "Не удалось записать расход в таблицу. Попробуйте ещё раз.",
            reply_markup=get_main_menu(),
        )
        return

    await clear_fsm_keep_project(state)
    await callback.message.answer(  # type: ignore[union-attr]
        f"✅ Расход записан: {parsed.description} — {format_amount(parsed.amount)}",
        reply_markup=get_main_menu(),
    )


@router.callback_query(
    ExpenseStates.waiting_confirmation, ConfirmCallback.filter(F.action == "no")
)
async def handle_expense_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    """Cancel the expense recording."""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)  # type: ignore[union-attr]
    await clear_fsm_keep_project(state)
    await callback.message.answer(  # type: ignore[union-attr]
        "Расход отменён.", reply_markup=get_main_menu()
    )


# ------------------------------------------------------------------
# Text → expense (catch-all — LAST in router, no StateFilter)
# ------------------------------------------------------------------


async def _resolve_active_project(
    message: Message,
    state: FSMContext,
    project_repo: ProjectRepo,  # TODO: move to service layer
) -> Project | None:
    """Resolve the active project from FSM data. Returns None and replies on failure."""
    # Clear stale FSM state from abandoned flows
    if await state.get_state() is not None:
        await clear_fsm_keep_project(state)

    data = await state.get_data()
    active_project_id = data.get("active_project_id")
    if not active_project_id:
        await message.answer("Сначала выберите объект: /objects", reply_markup=get_main_menu())
        return None

    try:
        project_id = ProjectId(uuid.UUID(active_project_id))
    except ValueError:
        await message.answer(
            "Некорректный идентификатор объекта. Выберите другой: /objects",
            reply_markup=get_main_menu(),
        )
        return None

    project = await project_repo.get_by_id(project_id)
    if project is None:
        await message.answer(
            "Активный объект не найден. Выберите другой: /objects", reply_markup=get_main_menu()
        )
    return project


@router.message(F.text, ~F.text.startswith("/"))
async def handle_expense_text(
    message: Message,
    state: FSMContext,
    project_repo: FromDishka[ProjectRepo],
    llm_models: FromDishka[LLMModels],
) -> None:
    """Parse a free-text message as an expense via LLM.

    Registered last in the router so that state-specific handlers
    (waiting_amount, waiting_confirmation) take priority.
    Other routers (projects, objects) are included before this one
    in the dispatcher, so their handlers also take priority.
    """
    text = (message.text or "").strip()
    if not text or text in MENU_BUTTONS:
        return

    project = await _resolve_active_project(message, state, project_repo)
    if project is None:
        return

    await message.answer("Распознаю расход… ⏳")

    try:
        result = await text_expense_agent.run(text, model=llm_models.text)
    except Exception:  # noqa: BLE001
        logger.exception("LLM expense parsing failed", user_text=text)
        await message.answer(
            "Не удалось распознать расход. Попробуйте ещё раз или переформулируйте.",
            reply_markup=get_main_menu(),
        )
        return

    parsed = result.output
    expense_data: dict[str, Any] = {
        "expense_description": parsed.description,
        "expense_category": parsed.category,
        "expense_notes": parsed.notes,
        "expense_project_address": project.address,
        "expense_spreadsheet_id": project.spreadsheet_id,
    }

    if parsed.amount is None:
        await state.set_state(ExpenseStates.waiting_amount)
        await state.update_data(**expense_data)
        await message.answer(
            f"Распознано: <b>{parsed.description}</b> ({parsed.category})\n\n"
            "Не удалось определить сумму. Введите сумму в рублях:"
        )
        return

    expense_data["expense_amount"] = parsed.amount
    await state.set_state(ExpenseStates.waiting_confirmation)
    await state.update_data(**expense_data)
    await message.answer(
        _build_confirmation_text(
            parsed.description, parsed.amount, parsed.category, project.address, parsed.notes
        ),
        reply_markup=get_confirm_keyboard(),
    )
