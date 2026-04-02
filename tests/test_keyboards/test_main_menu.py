from foreman_expense_bot.bot.keyboards.main_menu import (
    BTN_ARCHIVE,
    BTN_BALANCE,
    BTN_EXPENSE,
    BTN_HELPERS,
    BTN_OBJECTS,
    BTN_TRANSFER,
    get_main_menu,
)
from foreman_expense_bot.bot.middlewares.auth import UserRole


def test_foreman_menu_button_texts() -> None:
    kb = get_main_menu(UserRole.foreman)
    texts = {btn.text for row in kb.keyboard for btn in row}
    assert texts == {BTN_EXPENSE, BTN_TRANSFER, BTN_BALANCE, BTN_OBJECTS, BTN_HELPERS, BTN_ARCHIVE}


def test_helper_menu_button_texts() -> None:
    kb = get_main_menu(UserRole.helper)
    texts = {btn.text for row in kb.keyboard for btn in row}
    assert texts == {BTN_EXPENSE, BTN_TRANSFER, BTN_BALANCE, BTN_OBJECTS}


def test_foreman_menu_layout() -> None:
    kb = get_main_menu(UserRole.foreman)
    assert len(kb.keyboard) == 3
    assert len(kb.keyboard[0]) == 2
    assert len(kb.keyboard[1]) == 2
    assert len(kb.keyboard[2]) == 2


def test_helper_menu_layout_2x2() -> None:
    kb = get_main_menu(UserRole.helper)
    assert len(kb.keyboard) == 2
    assert all(len(row) == 2 for row in kb.keyboard)


def test_resize_keyboard() -> None:
    assert get_main_menu(UserRole.foreman).resize_keyboard is True
    assert get_main_menu(UserRole.helper).resize_keyboard is True
