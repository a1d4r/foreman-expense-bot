"""Main reply keyboard for the bot."""

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from foreman_expense_bot.bot.middlewares.auth import UserRole

BTN_EXPENSE = "🧾 Расход"
BTN_TRANSFER = "💸 Перевод"
BTN_BALANCE = "📊 Баланс"
BTN_OBJECTS = "🏗 Объекты"
BTN_HELPERS = "👷 Помощники"
BTN_ARCHIVE = "📦 Архив"

MENU_BUTTONS = frozenset({
    BTN_EXPENSE,
    BTN_TRANSFER,
    BTN_BALANCE,
    BTN_OBJECTS,
    BTN_HELPERS,
    BTN_ARCHIVE,
})


def get_main_menu(role: UserRole) -> ReplyKeyboardMarkup:
    """Return the main reply keyboard.

    Foreman gets 2x2 + management row; helper gets 2x2 only.
    """
    rows: list[list[KeyboardButton]] = [
        [KeyboardButton(text=BTN_EXPENSE), KeyboardButton(text=BTN_TRANSFER)],
        [KeyboardButton(text=BTN_BALANCE), KeyboardButton(text=BTN_OBJECTS)],
    ]
    if role == UserRole.foreman:
        rows.append([KeyboardButton(text=BTN_HELPERS), KeyboardButton(text=BTN_ARCHIVE)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)
