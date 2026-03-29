"""Main reply keyboard for the bot."""

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

BTN_EXPENSE = "🧾 Расход"
BTN_TRANSFER = "💸 Перевод"
BTN_BALANCE = "📊 Баланс"
BTN_OBJECTS = "🏗 Объекты"


def get_main_menu() -> ReplyKeyboardMarkup:
    """Return the main 2x2 reply keyboard."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_EXPENSE), KeyboardButton(text=BTN_TRANSFER)],
            [KeyboardButton(text=BTN_BALANCE), KeyboardButton(text=BTN_OBJECTS)],
        ],
        resize_keyboard=True,
    )
