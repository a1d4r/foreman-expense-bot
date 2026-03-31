from types import SimpleNamespace

import uuid

from foreman_expense_bot.bot.keyboards.inline import (
    EXPENSE_CATEGORIES,
    PAYMENT_METHODS,
    TRANSFER_PURPOSES,
    CategoryCallback,
    ConfirmCallback,
    CreateProjectCallback,
    HelperCallback,
    ManageHelperCallback,
    PaymentMethodCallback,
    ProjectCallback,
    TransferPurposeCallback,
    get_category_keyboard,
    get_confirm_keyboard,
    get_helper_list_keyboard,
    get_payment_method_keyboard,
    get_project_list_keyboard,
    get_skip_keyboard,
    get_transfer_purpose_keyboard,
)


def _make_project(address: str = "ул. Ленина 1") -> SimpleNamespace:
    return SimpleNamespace(id=uuid.uuid4(), address=address)


def _make_helper(
    display_name: str | None = "Иван", username: str | None = "ivan", telegram_id: int = 123
) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(), display_name=display_name, username=username, telegram_id=telegram_id
    )


# --- Project list keyboard ---


def test_project_list_keyboard() -> None:
    projects = [_make_project("Адрес 1"), _make_project("Адрес 2"), _make_project("Адрес 3")]
    kb = get_project_list_keyboard(projects)
    buttons = [btn for row in kb.inline_keyboard for btn in row]
    assert len(buttons) == 3
    assert [b.text for b in buttons] == ["Адрес 1", "Адрес 2", "Адрес 3"]


def test_project_list_empty() -> None:
    kb = get_project_list_keyboard([])
    assert kb.inline_keyboard == []


def test_project_list_with_new_button() -> None:
    projects = [_make_project("Адрес 1"), _make_project("Адрес 2")]
    kb = get_project_list_keyboard(projects, show_new_button=True)
    buttons = [btn for row in kb.inline_keyboard for btn in row]
    assert len(buttons) == 3
    assert buttons[0].text == "Адрес 1"
    assert buttons[1].text == "Адрес 2"
    assert buttons[2].text == "➕ Новый объект"


def test_project_list_without_new_button() -> None:
    projects = [_make_project("Адрес 1")]
    kb = get_project_list_keyboard(projects, show_new_button=False)
    buttons = [btn for row in kb.inline_keyboard for btn in row]
    assert len(buttons) == 1
    assert buttons[0].text == "Адрес 1"


def test_project_callback_pack_unpack() -> None:
    pid = str(uuid.uuid4())
    cb = ProjectCallback(action="select", id=pid)
    packed = cb.pack()
    unpacked = ProjectCallback.unpack(packed)
    assert unpacked.action == "select"
    assert unpacked.id == pid


# --- Category keyboard ---


def test_category_keyboard_has_all_categories() -> None:
    kb = get_category_keyboard()
    texts = [btn.text for row in kb.inline_keyboard for btn in row]
    assert texts == list(EXPENSE_CATEGORIES)


def test_category_callback_roundtrip() -> None:
    for cat in EXPENSE_CATEGORIES:
        cb = CategoryCallback(value=cat)
        assert CategoryCallback.unpack(cb.pack()).value == cat


# --- Payment method keyboard ---


def test_payment_method_keyboard() -> None:
    kb = get_payment_method_keyboard()
    texts = [btn.text for row in kb.inline_keyboard for btn in row]
    assert texts == list(PAYMENT_METHODS)


def test_payment_method_callback_roundtrip() -> None:
    cb = PaymentMethodCallback(value="Наличные")
    assert PaymentMethodCallback.unpack(cb.pack()).value == "Наличные"


# --- Transfer purpose keyboard ---


def test_transfer_purpose_keyboard() -> None:
    kb = get_transfer_purpose_keyboard()
    texts = [btn.text for row in kb.inline_keyboard for btn in row]
    assert texts == list(TRANSFER_PURPOSES)


def test_transfer_purpose_callback_roundtrip() -> None:
    cb = TransferPurposeCallback(value="Аванс")
    assert TransferPurposeCallback.unpack(cb.pack()).value == "Аванс"


# --- Confirm keyboard ---


def test_confirm_keyboard() -> None:
    kb = get_confirm_keyboard()
    buttons = [btn for row in kb.inline_keyboard for btn in row]
    assert len(buttons) == 2
    assert buttons[0].text == "Да"
    assert buttons[1].text == "Нет"


def test_confirm_callback_values() -> None:
    yes = ConfirmCallback.unpack(ConfirmCallback(action="yes").pack())
    no = ConfirmCallback.unpack(ConfirmCallback(action="no").pack())
    assert yes.action == "yes"
    assert no.action == "no"


# --- Skip keyboard ---


def test_skip_keyboard() -> None:
    kb = get_skip_keyboard()
    buttons = [btn for row in kb.inline_keyboard for btn in row]
    assert len(buttons) == 1
    assert buttons[0].text == "Пропустить"


def test_skip_uses_confirm_callback() -> None:
    kb = get_skip_keyboard()
    data = kb.inline_keyboard[0][0].callback_data
    assert data is not None
    cb = ConfirmCallback.unpack(data)
    assert cb.action == "skip"


# --- Helper list keyboard ---


def test_helper_list_keyboard_display_name() -> None:
    helpers = [_make_helper(display_name="Петя"), _make_helper(display_name="Вася")]
    kb = get_helper_list_keyboard(helpers)
    texts = [btn.text for row in kb.inline_keyboard for btn in row]
    assert texts == ["❌ Петя", "❌ Вася", "➕ Добавить помощника"]


def test_helper_list_keyboard_fallback_to_username() -> None:
    h = _make_helper(display_name=None, username="ivan_helper")
    kb = get_helper_list_keyboard([h])
    assert kb.inline_keyboard[0][0].text == "❌ @ivan_helper"


def test_helper_list_keyboard_fallback_to_telegram_id() -> None:
    h = _make_helper(display_name=None, username=None, telegram_id=999)
    kb = get_helper_list_keyboard([h])
    assert kb.inline_keyboard[0][0].text == "❌ 999"


def test_helper_list_empty() -> None:
    kb = get_helper_list_keyboard([])
    assert len(kb.inline_keyboard) == 1
    assert kb.inline_keyboard[0][0].text == "➕ Добавить помощника"


def test_helper_callback_roundtrip() -> None:
    hid = str(uuid.uuid4())
    cb = HelperCallback(action="revoke", id=hid)
    unpacked = HelperCallback.unpack(cb.pack())
    assert unpacked.action == "revoke"
    assert unpacked.id == hid


def test_manage_helper_callback_roundtrip() -> None:
    cb = ManageHelperCallback(action="add")
    unpacked = ManageHelperCallback.unpack(cb.pack())
    assert unpacked.action == "add"


def test_create_project_callback_roundtrip() -> None:
    cb = CreateProjectCallback(action="new")
    unpacked = CreateProjectCallback.unpack(cb.pack())
    assert unpacked.action == "new"


def test_expense_categories_derived_from_schema() -> None:
    """EXPENSE_CATEGORIES is derived from ExpenseCategory Literal, not hardcoded."""
    assert len(EXPENSE_CATEGORIES) == 4
    assert "Материалы" in EXPENSE_CATEGORIES
    assert "Прочее" in EXPENSE_CATEGORIES
