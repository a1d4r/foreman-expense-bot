"""Handlers for recording client transfers: /transfer FSM flow."""

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from dishka import FromDishka
from loguru import logger

from foreman_expense_bot.bot.handlers.utils import (
    clear_fsm_keep_project,
    format_amount,
    is_fsm_interrupt,
    parse_positive_amount,
    resolve_active_project,
)
from foreman_expense_bot.bot.keyboards.inline import (
    ConfirmCallback,
    PaymentMethodCallback,
    TransferPurposeCallback,
    get_confirm_keyboard,
    get_payment_method_keyboard,
    get_transfer_purpose_keyboard,
)
from foreman_expense_bot.bot.keyboards.main_menu import BTN_TRANSFER, get_main_menu
from foreman_expense_bot.bot.middlewares.auth import UserRole
from foreman_expense_bot.bot.states.transfer import TransferStates
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.services.google_errors import GoogleAPIError
from foreman_expense_bot.services.transfer_service import TransferService

router = Router(name="transfers")


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


def _build_confirmation(amount: float, payment_method: str, purpose: str, address: str) -> str:
    return "\n".join([
        "Перевод:",
        "",
        f"<b>Сумма:</b> {format_amount(amount)}",
        f"<b>Способ:</b> {payment_method}",
        f"<b>Назначение:</b> {purpose}",
        f"<b>Объект:</b> {address}",
        "",
        "Записать?",
    ])


# ------------------------------------------------------------------
# Entry point: /transfer command or "💸 Перевод" button
# ------------------------------------------------------------------


@router.message(Command("transfer"))
@router.message(F.text == BTN_TRANSFER)
async def start_transfer(
    message: Message, state: FSMContext, project_repo: FromDishka[ProjectRepo], user_role: UserRole
) -> None:
    """Start the transfer recording flow."""
    await clear_fsm_keep_project(state)

    project = await resolve_active_project(message, state, project_repo, user_role)
    if project is None:
        return

    await state.update_data(
        transfer_project_address=project.address, transfer_spreadsheet_id=project.spreadsheet_id
    )
    await state.set_state(TransferStates.waiting_amount)
    await message.answer(f"Объект: <b>{project.address}</b>\n\nВведите сумму перевода в рублях:")


# ------------------------------------------------------------------
# Step 1: Amount input
# ------------------------------------------------------------------


@router.message(TransferStates.waiting_amount, F.text)
async def handle_amount(message: Message, state: FSMContext, user_role: UserRole) -> None:
    """Receive and validate the transfer amount."""
    if is_fsm_interrupt(message.text):
        await clear_fsm_keep_project(state)
        await message.answer("Ввод перевода отменён.", reply_markup=get_main_menu(user_role))
        return

    text = (message.text or "").strip()
    amount = parse_positive_amount(text)
    if amount is None:
        await message.answer("Введите корректную сумму (число больше 0):")
        return

    await state.update_data(transfer_amount=amount)
    await state.set_state(TransferStates.waiting_payment_method)
    await message.answer("Способ оплаты:", reply_markup=get_payment_method_keyboard())


# ------------------------------------------------------------------
# Step 2: Payment method selection
# ------------------------------------------------------------------


@router.callback_query(TransferStates.waiting_payment_method, PaymentMethodCallback.filter())
async def handle_payment_method(
    callback: CallbackQuery, callback_data: PaymentMethodCallback, state: FSMContext
) -> None:
    """Receive payment method selection."""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)  # type: ignore[union-attr]

    await state.update_data(transfer_payment_method=callback_data.value)
    await state.set_state(TransferStates.waiting_purpose)
    await callback.message.answer(  # type: ignore[union-attr]
        "Назначение перевода:", reply_markup=get_transfer_purpose_keyboard()
    )


# ------------------------------------------------------------------
# Step 3: Purpose selection
# ------------------------------------------------------------------


@router.callback_query(TransferStates.waiting_purpose, TransferPurposeCallback.filter())
async def handle_purpose(
    callback: CallbackQuery, callback_data: TransferPurposeCallback, state: FSMContext
) -> None:
    """Receive purpose selection and show confirmation."""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)  # type: ignore[union-attr]

    await state.update_data(transfer_purpose=callback_data.value)
    await state.set_state(TransferStates.waiting_confirmation)

    data = await state.get_data()
    text = _build_confirmation(
        amount=data["transfer_amount"],
        payment_method=data["transfer_payment_method"],
        purpose=callback_data.value,
        address=data["transfer_project_address"],
    )
    await callback.message.answer(  # type: ignore[union-attr]
        text, reply_markup=get_confirm_keyboard()
    )


# ------------------------------------------------------------------
# Step 4: Confirmation
# ------------------------------------------------------------------


@router.callback_query(
    TransferStates.waiting_confirmation, ConfirmCallback.filter(F.action == "yes")
)
async def handle_confirm(
    callback: CallbackQuery,
    state: FSMContext,
    transfer_service: FromDishka[TransferService],
    user_role: UserRole,
) -> None:
    """Confirm and write the transfer to Google Sheets."""
    await callback.answer()
    data = await state.get_data()

    await callback.message.edit_reply_markup(reply_markup=None)  # type: ignore[union-attr]

    try:
        balance = await transfer_service.record_transfer(
            spreadsheet_id=data["transfer_spreadsheet_id"],
            amount=data["transfer_amount"],
            payment_method=data["transfer_payment_method"],
            purpose=data["transfer_purpose"],
        )
    except GoogleAPIError:
        logger.exception("Failed to write transfer to Sheets")
        await clear_fsm_keep_project(state)
        await callback.message.answer(  # type: ignore[union-attr]
            "Не удалось записать перевод в таблицу. Попробуйте ещё раз.",
            reply_markup=get_main_menu(user_role),
        )
        return

    await clear_fsm_keep_project(state)

    amount_str = format_amount(data["transfer_amount"])
    text = f"✅ Перевод записан: {amount_str} ({data['transfer_payment_method']})"
    if balance is not None:
        text += f"\nОстаток у прораба: {format_amount(balance)}"

    await callback.message.answer(text, reply_markup=get_main_menu(user_role))  # type: ignore[union-attr]


@router.callback_query(
    TransferStates.waiting_confirmation, ConfirmCallback.filter(F.action == "no")
)
async def handle_cancel(callback: CallbackQuery, state: FSMContext, user_role: UserRole) -> None:
    """Cancel the transfer recording."""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)  # type: ignore[union-attr]
    await clear_fsm_keep_project(state)
    await callback.message.answer(  # type: ignore[union-attr]
        "Перевод отменён.", reply_markup=get_main_menu(user_role)
    )
