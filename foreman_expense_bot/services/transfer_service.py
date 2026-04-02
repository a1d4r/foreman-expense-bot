"""Transfer orchestration service: record client transfers to Google Sheets."""

import datetime

import logfire

from loguru import logger

from foreman_expense_bot.config import Settings
from foreman_expense_bot.services.google_errors import GoogleAPIError
from foreman_expense_bot.services.sheets.client import SheetsClient
from foreman_expense_bot.services.spreadsheet_lock import SpreadsheetLockManager

TRANSFERS_SHEET = "Переводы"


class TransferService:
    """Orchestrates transfer recording: validated data -> Sheets row."""

    def __init__(
        self, sheets_client: SheetsClient, settings: Settings, lock_manager: SpreadsheetLockManager
    ) -> None:
        self._sheets_client = sheets_client
        self._tz = settings.timezone
        self._lock_manager = lock_manager

    def _today(self) -> datetime.date:
        return datetime.datetime.now(tz=self._tz).date()

    async def record_transfer(
        self,
        *,
        spreadsheet_id: str,
        amount: float,
        payment_method: str,
        purpose: str,
        notes: str = "",
    ) -> float | None:
        """Write a transfer row to the Переводы sheet.

        Returns the computed balance (float) or None if it couldn't be read.
        """
        with logfire.span(
            "Recording transfer",
            spreadsheet_id=spreadsheet_id,
            amount=amount,
            payment_method=payment_method,
        ):
            today_str = self._today().strftime("%d.%m.%Y")

            async with self._lock_manager.get(spreadsheet_id):
                # Determine next row number for the balance formula.
                existing = await self._sheets_client.get_values(
                    spreadsheet_id, f"{TRANSFERS_SHEET}!A:A"
                )
                next_row = len(existing) + 1

                # Running balance: cumulative transfers minus expenses up to this date.
                balance_formula = (
                    f"=SUM($B$2:B{next_row})"
                    f"-SUMIFS('Расходы'!D:D,'Расходы'!A:A,\"<=\"&A{next_row})"
                )

                row: list[object] = [
                    today_str,
                    amount,
                    payment_method,
                    purpose,
                    balance_formula,
                    notes,
                ]

                logger.info(
                    "Recording transfer",
                    spreadsheet_id=spreadsheet_id,
                    amount=amount,
                    payment_method=payment_method,
                    purpose=purpose,
                )
                await self._sheets_client.append_row(spreadsheet_id, TRANSFERS_SHEET, row)

                # Read back the computed balance value.
                try:
                    values = await self._sheets_client.get_values(
                        spreadsheet_id, f"{TRANSFERS_SHEET}!E{next_row}"
                    )
                    if values and values[0]:
                        return float(values[0][0])
                except GoogleAPIError:
                    logger.warning("Could not read back balance after transfer recording")

            return None
