from foreman_expense_bot.bot.keyboards.main_menu import (
    BTN_BALANCE,
    BTN_EXPENSE,
    BTN_OBJECTS,
    BTN_TRANSFER,
    get_main_menu,
)


def test_main_menu_has_four_buttons() -> None:
    kb = get_main_menu()
    all_buttons = [btn for row in kb.keyboard for btn in row]
    assert len(all_buttons) == 4


def test_main_menu_button_texts() -> None:
    kb = get_main_menu()
    texts = {btn.text for row in kb.keyboard for btn in row}
    assert texts == {BTN_EXPENSE, BTN_TRANSFER, BTN_BALANCE, BTN_OBJECTS}


def test_main_menu_resize_keyboard() -> None:
    kb = get_main_menu()
    assert kb.resize_keyboard is True


def test_main_menu_layout_2x2() -> None:
    kb = get_main_menu()
    assert len(kb.keyboard) == 2
    assert all(len(row) == 2 for row in kb.keyboard)
