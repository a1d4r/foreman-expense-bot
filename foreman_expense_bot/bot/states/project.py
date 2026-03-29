"""FSM states for project creation flow."""

from aiogram.fsm.state import State, StatesGroup


class CreateProjectStates(StatesGroup):
    """States for /new command — creating a new project."""

    waiting_address = State()
    waiting_client_name = State()
    waiting_client_email = State()
