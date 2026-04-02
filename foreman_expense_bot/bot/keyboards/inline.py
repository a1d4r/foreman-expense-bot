"""Inline keyboards and CallbackData definitions."""

from typing import TYPE_CHECKING, Literal, Protocol, get_args

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from foreman_expense_bot.services.llm.schemas import ExpenseCategory

if TYPE_CHECKING:
    import uuid

    from collections.abc import Sequence


class HasIdAndAddress(Protocol):
    @property
    def id(self) -> uuid.UUID: ...
    @property
    def address(self) -> str: ...


class HasHelperFields(Protocol):
    @property
    def id(self) -> uuid.UUID: ...
    @property
    def display_name(self) -> str | None: ...
    @property
    def username(self) -> str | None: ...
    @property
    def telegram_id(self) -> int: ...


EXPENSE_CATEGORIES: tuple[str, ...] = get_args(ExpenseCategory.__value__)
PAYMENT_METHODS = ("СБП", "Наличные", "Карта")
TRANSFER_PURPOSES = ("Аванс", "Материалы", "Работа", "Другое")


# --- CallbackData classes ---


class ProjectCallback(CallbackData, prefix="project"):
    action: Literal["select", "archive"]
    id: str


class CategoryCallback(CallbackData, prefix="cat"):
    value: str


class PaymentMethodCallback(CallbackData, prefix="pay"):
    value: str


class TransferPurposeCallback(CallbackData, prefix="purpose"):
    value: str


class ConfirmCallback(CallbackData, prefix="confirm"):
    action: Literal["yes", "no", "skip"]


class HelperCallback(CallbackData, prefix="helper"):
    action: Literal["revoke"]
    id: str


class ManageHelperCallback(CallbackData, prefix="manage_helper"):
    action: Literal["add"]


class CreateProjectCallback(CallbackData, prefix="create_project"):
    action: Literal["new"]


class ArchiveActionCallback(CallbackData, prefix="archive_action"):
    action: Literal["start"]


# --- Factory functions ---


def get_archive_action_keyboard() -> InlineKeyboardMarkup:
    """Inline keyboard with a single 'Archive a project' button."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🗄 Архивировать объект",
                    callback_data=ArchiveActionCallback(action="start").pack(),
                )
            ]
        ]
    )


def get_project_list_keyboard(
    projects: Sequence[HasIdAndAddress],
    *,
    action: Literal["select", "archive"] = "select",
    show_new_button: bool = False,
) -> InlineKeyboardMarkup:
    """Inline keyboard with one button per project (address as text)."""
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text=p.address, callback_data=ProjectCallback(action=action, id=str(p.id)).pack()
            )
        ]
        for p in projects
    ]
    if show_new_button:
        rows.append([
            InlineKeyboardButton(
                text="➕ Новый объект", callback_data=CreateProjectCallback(action="new").pack()
            )
        ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_category_keyboard() -> InlineKeyboardMarkup:
    """Inline keyboard for expense category selection."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=cat, callback_data=CategoryCallback(value=cat).pack())]
            for cat in EXPENSE_CATEGORIES
        ]
    )


def get_payment_method_keyboard() -> InlineKeyboardMarkup:
    """Inline keyboard for payment method selection."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=method, callback_data=PaymentMethodCallback(value=method).pack()
                )
            ]
            for method in PAYMENT_METHODS
        ]
    )


def get_transfer_purpose_keyboard() -> InlineKeyboardMarkup:
    """Inline keyboard for transfer purpose selection."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=purpose, callback_data=TransferPurposeCallback(value=purpose).pack()
                )
            ]
            for purpose in TRANSFER_PURPOSES
        ]
    )


def get_confirm_keyboard() -> InlineKeyboardMarkup:
    """Inline keyboard with Yes/No confirmation buttons."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Да", callback_data=ConfirmCallback(action="yes").pack()
                ),
                InlineKeyboardButton(
                    text="Нет", callback_data=ConfirmCallback(action="no").pack()
                ),
            ]
        ]
    )


def get_skip_keyboard() -> InlineKeyboardMarkup:
    """Inline keyboard with a single 'Skip' button for optional FSM steps."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Пропустить", callback_data=ConfirmCallback(action="skip").pack()
                )
            ]
        ]
    )


def helper_label(display_name: str | None, username: str | None, telegram_id: int) -> str:
    """Format a helper's name for display: display_name → @username → telegram_id."""
    if display_name:
        return display_name
    if username:
        return f"@{username}"
    return str(telegram_id)


def get_helper_list_keyboard(helpers: Sequence[HasHelperFields]) -> InlineKeyboardMarkup:
    """Inline keyboard with revoke buttons for each helper and an add button."""
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text=f"❌ {helper_label(h.display_name, h.username, h.telegram_id)}",
                callback_data=HelperCallback(action="revoke", id=str(h.id)).pack(),
            )
        ]
        for h in helpers
    ]
    rows.append([
        InlineKeyboardButton(
            text="➕ Добавить помощника", callback_data=ManageHelperCallback(action="add").pack()
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)
