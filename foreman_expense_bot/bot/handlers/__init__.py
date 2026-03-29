"""Bot handlers."""

from foreman_expense_bot.bot.handlers.expenses import router as expenses_router
from foreman_expense_bot.bot.handlers.objects import router as objects_router
from foreman_expense_bot.bot.handlers.projects import router as projects_router
from foreman_expense_bot.bot.handlers.start import router as start_router

__all__ = ["expenses_router", "objects_router", "projects_router", "start_router"]
