"""Handlers for managing helpers: /helpers command, add via forwarded message, revoke."""

import uuid

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, MessageOriginUser
from dishka import FromDishka
from loguru import logger

from foreman_expense_bot.bot.handlers.utils import clear_fsm_keep_project, is_fsm_interrupt
from foreman_expense_bot.bot.keyboards.inline import (
    HelperCallback,
    ManageHelperCallback,
    get_helper_list_keyboard,
    helper_label,
)
from foreman_expense_bot.bot.keyboards.main_menu import BTN_HELPERS, get_main_menu
from foreman_expense_bot.bot.middlewares.auth import UserRole
from foreman_expense_bot.bot.states.helpers import AddHelperStates
from foreman_expense_bot.repositories.exceptions import (
    HelperAlreadyActiveError,
    HelperNotFoundError,
)
from foreman_expense_bot.repositories.helper_repo import HelperRepo
from foreman_expense_bot.types import HelperId, TelegramId

router = Router(name="helpers")


async def _show_helper_list(message: Message, helper_repo: HelperRepo) -> None:
    helpers = await helper_repo.list_active()
    if helpers:
        lines = [f"• {helper_label(h.display_name, h.username, h.telegram_id)}" for h in helpers]
        text = "Помощники:\n\n" + "\n".join(lines)
    else:
        text = "Помощников пока нет."
    await message.answer(text, reply_markup=get_helper_list_keyboard(helpers))


# ------------------------------------------------------------------
# /helpers — show list
# ------------------------------------------------------------------


@router.message(Command("helpers"))
@router.message(F.text == BTN_HELPERS)
async def helpers_command(
    message: Message, state: FSMContext, user_role: UserRole, helper_repo: FromDishka[HelperRepo]
) -> None:
    if user_role != UserRole.foreman:
        await message.answer("Эта команда доступна только прорабу.")
        return
    await clear_fsm_keep_project(state)
    await _show_helper_list(message, helper_repo)


# ------------------------------------------------------------------
# Add helper: start FSM
# ------------------------------------------------------------------


@router.callback_query(ManageHelperCallback.filter(F.action == "add"))
async def start_add_helper(
    callback: CallbackQuery, state: FSMContext, user_role: UserRole
) -> None:
    if user_role != UserRole.foreman:
        await callback.answer("Только для прораба", show_alert=True)
        return
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)  # type: ignore[union-attr]
    await state.set_state(AddHelperStates.waiting_forward)
    await callback.message.answer(  # type: ignore[union-attr]
        "Перешлите сообщение от человека, которого хотите добавить как помощника.\n\n"
        "Для отмены — /cancel"
    )


# ------------------------------------------------------------------
# Add helper: cancel
# ------------------------------------------------------------------


@router.message(AddHelperStates.waiting_forward, Command("cancel"))
async def cancel_add_helper(
    message: Message, state: FSMContext, helper_repo: FromDishka[HelperRepo]
) -> None:
    await clear_fsm_keep_project(state)
    await _show_helper_list(message, helper_repo)


# ------------------------------------------------------------------
# Add helper: forwarded message
# ------------------------------------------------------------------


@router.message(AddHelperStates.waiting_forward, F.forward_origin)
async def handle_forwarded_message(
    message: Message, state: FSMContext, helper_repo: FromDishka[HelperRepo]
) -> None:
    origin = message.forward_origin
    if not isinstance(origin, MessageOriginUser):
        # MessageOriginHiddenUser, MessageOriginChat, MessageOriginChannel
        await message.answer(
            "У этого пользователя скрыта пересылка сообщений — невозможно определить его ID.\n\n"
            "Попросите его отправить /start боту, или перешлите сообщение от другого человека.\n"
            "Для отмены — /cancel"
        )
        return

    sender = origin.sender_user
    if sender.is_bot:
        await message.answer(
            "Нельзя добавить бота как помощника.\nПерешлите сообщение от человека."
        )
        return

    telegram_id = TelegramId(sender.id)
    username = sender.username
    display_name = sender.full_name
    label = helper_label(display_name, username, telegram_id)

    try:
        await helper_repo.add(
            telegram_id=telegram_id, username=username, display_name=display_name
        )
    except HelperAlreadyActiveError:
        await clear_fsm_keep_project(state)
        await message.answer(f"{label} уже является помощником.")
        await _show_helper_list(message, helper_repo)
        return

    await clear_fsm_keep_project(state)
    await message.answer(f"✅ {label} добавлен как помощник.")

    try:
        await message.bot.send_message(  # type: ignore[union-attr]
            telegram_id,
            "Вас добавили как помощника. Теперь вы можете вносить расходы и переводы.\n"
            "Начните с /start",
        )
    except Exception:  # noqa: BLE001
        logger.info("Could not notify helper {} — bot may be blocked", telegram_id)

    await _show_helper_list(message, helper_repo)


# ------------------------------------------------------------------
# Add helper: invalid input
# ------------------------------------------------------------------


@router.message(AddHelperStates.waiting_forward)
async def handle_invalid_input(message: Message, state: FSMContext, user_role: UserRole) -> None:
    if is_fsm_interrupt(message.text):
        await clear_fsm_keep_project(state)
        await message.answer(
            "Добавление помощника отменено.", reply_markup=get_main_menu(user_role)
        )
        return
    await message.answer("Перешлите сообщение от помощника.\nДля отмены — /cancel")


# ------------------------------------------------------------------
# Revoke helper
# ------------------------------------------------------------------


@router.callback_query(HelperCallback.filter(F.action == "revoke"))
async def revoke_helper(
    callback: CallbackQuery,
    callback_data: HelperCallback,
    user_role: UserRole,
    helper_repo: FromDishka[HelperRepo],
) -> None:
    if user_role != UserRole.foreman:
        await callback.answer("Только для прораба", show_alert=True)
        return
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)  # type: ignore[union-attr]

    helper_id = HelperId(uuid.UUID(callback_data.id))
    try:
        helper = await helper_repo.revoke(helper_id)
    except HelperNotFoundError:
        logger.warning("Helper {} not found for revocation", callback_data.id)
        await callback.message.answer("Помощник не найден.")  # type: ignore[union-attr]
        await _show_helper_list(callback.message, helper_repo)  # type: ignore[arg-type]
        return

    label = helper_label(helper.display_name, helper.username, helper.telegram_id)
    await callback.message.answer(f"❌ {label} удалён из помощников.")  # type: ignore[union-attr]

    await _show_helper_list(callback.message, helper_repo)  # type: ignore[arg-type]
