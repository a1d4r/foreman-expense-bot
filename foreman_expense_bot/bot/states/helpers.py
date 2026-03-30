"""FSM states for helper management."""

from aiogram.fsm.state import State, StatesGroup


class AddHelperStates(StatesGroup):
    waiting_forward = State()
