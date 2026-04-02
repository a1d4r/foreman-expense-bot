"""FSM states for project creation and archiving flows."""

from aiogram.fsm.state import State, StatesGroup


class CreateProjectStates(StatesGroup):
    """States for /new command — creating a new project."""

    waiting_address = State()
    waiting_client_name = State()
    waiting_client_email = State()


class ArchiveProjectStates(StatesGroup):
    """States for /archive command — archiving a project."""

    waiting_confirmation = State()
