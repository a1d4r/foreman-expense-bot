"""Bot handlers."""

from foreman_expense_bot.bot.handlers.balance import router as balance_router
from foreman_expense_bot.bot.handlers.expenses import router as expenses_router
from foreman_expense_bot.bot.handlers.helpers import router as helpers_router
from foreman_expense_bot.bot.handlers.objects import router as objects_router
from foreman_expense_bot.bot.handlers.projects import router as projects_router
from foreman_expense_bot.bot.handlers.start import router as start_router
from foreman_expense_bot.bot.handlers.transfers import router as transfers_router

__all__ = [
    "balance_router",
    "expenses_router",
    "helpers_router",
    "objects_router",
    "projects_router",
    "start_router",
    "transfers_router",
]
