"""Shared utilities for bot handlers."""

from decimal import Decimal, InvalidOperation

from aiogram.fsm.context import FSMContext


async def clear_fsm_keep_project(state: FSMContext) -> None:
    """Clear FSM state/data but preserve ``active_project_id``."""
    data = await state.get_data()
    active_project_id = data.get("active_project_id")
    await state.clear()
    if active_project_id is not None:
        await state.update_data(active_project_id=active_project_id)


def format_amount(raw: object) -> str:
    """Format a value as a ruble amount string.

    Handles int, float, str, and Decimal inputs.
    Returns "0 ₽" for empty/unparseable values.
    """
    if raw is None or not str(raw):
        return "0 ₽"
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        return "0 ₽"
    if value == value.to_integral_value():
        return f"{int(value)} ₽"
    return f"{value:.2f} ₽"
