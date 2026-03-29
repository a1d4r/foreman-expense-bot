"""Expense orchestration service: LLM parse -> Google Sheets write."""

import datetime

from loguru import logger

from foreman_expense_bot.services.llm.schemas import TextExpenseResult
from foreman_expense_bot.services.sheets.client import SheetsClient

EXPENSES_SHEET = "Расходы"


class ExpenseService:
    """Orchestrates text expense recording: LLM parse result -> Sheets row."""

    def __init__(self, sheets_client: SheetsClient) -> None:
        self._sheets_client = sheets_client

    async def record_text_expense(
        self, *, spreadsheet_id: str, result: TextExpenseResult, recorder_name: str
    ) -> None:
        """Write a parsed text expense as a new row in the Расходы sheet.

        Row format: Дата | Категория | Поставщик/Описание | Сумма | Чек | Кто внёс | Примечание
        """
        # TODO: использовать московский часовой пояс (вынести в настройки)
        today = datetime.datetime.now(tz=datetime.UTC).date().strftime("%d.%m.%Y")
        row: list[object] = [
            today,
            result.category,
            result.description,
            result.amount,
            "—",
            recorder_name,
            result.notes or "",
        ]
        logger.info(
            "Recording text expense",
            spreadsheet_id=spreadsheet_id,
            description=result.description,
            amount=result.amount,
        )
        await self._sheets_client.append_row(spreadsheet_id, EXPENSES_SHEET, row)
