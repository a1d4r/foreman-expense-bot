"""Domain exceptions for repositories."""

from foreman_expense_bot.types import HelperId, TelegramId


class HelperAlreadyActiveError(Exception):
    """Raised when attempting to add a helper that is already active."""

    def __init__(self, telegram_id: TelegramId) -> None:
        self.telegram_id = telegram_id
        super().__init__(f"Helper with telegram_id={telegram_id} is already active")


class HelperNotFoundError(Exception):
    """Raised when a helper with the given ID does not exist."""

    def __init__(self, helper_id: HelperId) -> None:
        self.helper_id = helper_id
        super().__init__(f"Helper {helper_id} not found")
