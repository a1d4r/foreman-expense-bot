"""FSM states for expense confirmation flow."""

from aiogram.fsm.state import State, StatesGroup


class ExpenseStates(StatesGroup):
    """States for the expense recording flow."""

    waiting_amount = State()
    waiting_confirmation = State()
    waiting_receipt_amount = State()
    waiting_receipt_confirmation = State()
