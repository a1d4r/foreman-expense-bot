"""FSM states for transfer recording flow."""

from aiogram.fsm.state import State, StatesGroup


class TransferStates(StatesGroup):
    """States for /transfer command — recording a client transfer."""

    waiting_amount = State()
    waiting_payment_method = State()
    waiting_purpose = State()
    waiting_confirmation = State()
