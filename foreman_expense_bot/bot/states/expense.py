"""FSM states for expense confirmation flow."""

from aiogram.fsm.state import State, StatesGroup


class ExpenseStates(StatesGroup):
    """States for confirming an unrecognized expense."""

    waiting_confirmation = State()
