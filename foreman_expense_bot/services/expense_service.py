"""Expense orchestration service: LLM parse -> Google Sheets write."""

import datetime
import re

import logfire

from loguru import logger

from foreman_expense_bot.config import Settings
from foreman_expense_bot.services.llm.schemas import ReceiptResult, TextExpenseResult
from foreman_expense_bot.services.sheets.client import SheetsClient
from foreman_expense_bot.services.storage.drive import DriveClient

EXPENSES_SHEET = "Расходы"

_FILENAME_UNSAFE = re.compile(r'[\\/:*?"<>|]')


def _sanitize_filename(name: str) -> str:
    """Remove characters unsafe for filenames and collapse whitespace."""
    return _FILENAME_UNSAFE.sub("", name).strip()[:80]


def _format_items_note(result: ReceiptResult) -> str:
    """Format receipt line items as a compact note string."""
    parts: list[str] = []
    for item in result.items:
        entry = item.name
        if item.quantity is not None and item.quantity != 1:
            entry += f" x{item.quantity:g}"
        if item.total_price is not None:
            entry += f" — {item.total_price:g} ₽"
        parts.append(entry)
    return "; ".join(parts)


class ExpenseService:
    """Orchestrates expense recording: LLM parse result -> Sheets row."""

    def __init__(
        self, sheets_client: SheetsClient, drive_client: DriveClient, settings: Settings
    ) -> None:
        self._sheets_client = sheets_client
        self._drive_client = drive_client
        self._tz = settings.timezone

    def _today(self) -> datetime.date:
        return datetime.datetime.now(tz=self._tz).date()

    async def record_text_expense(
        self, *, spreadsheet_id: str, result: TextExpenseResult, recorder_name: str
    ) -> None:
        """Write a parsed text expense as a new row in the Расходы sheet.

        Row format: Дата | Категория | Поставщик/Описание | Сумма | Чек | Кто внёс | Примечание
        """
        with logfire.span(
            "Recording text expense",
            spreadsheet_id=spreadsheet_id,
            description=result.description,
            amount=result.amount,
        ):
            today_str = self._today().strftime("%d.%m.%Y")
            row: list[object] = [
                today_str,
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

    async def record_receipt_expense(
        self,
        *,
        spreadsheet_id: str,
        result: ReceiptResult,
        file_bytes: bytes,
        mime_type: str,
        receipts_folder_id: str,
        recorder_name: str,
    ) -> None:
        """Upload receipt file to Drive and write expense row to Sheets.

        Row format: Дата | Категория | Поставщик/Описание | Сумма | Чек | Кто внёс | Примечание

        Note: we always use today's date (date of recording), not the date
        from the receipt. ReceiptResult.date is parsed by LLM but intentionally
        unused here — the sheet tracks when the expense was entered.
        """
        with logfire.span(
            "Recording receipt expense",
            spreadsheet_id=spreadsheet_id,
            description=result.description,
            amount=result.total,
        ):
            today = self._today()
            today_str = today.strftime("%d.%m.%Y")

            # Build Drive filename: YYYY-MM-DD_Description_Amount.ext
            ext = (
                "jpg"
                if "jpeg" in mime_type or "jpg" in mime_type
                else mime_type.rsplit("/", maxsplit=1)[-1]
            )
            desc_part = _sanitize_filename(result.description)
            amount_part = f"{result.total:g}" if result.total is not None else "0"
            filename = f"{today.isoformat()}_{desc_part}_{amount_part}.{ext}"

            logger.info(
                "Uploading receipt to Drive", filename=filename, folder_id=receipts_folder_id
            )
            drive_file = await self._drive_client.upload_file(
                file_bytes, filename, mime_type, receipts_folder_id
            )
            receipt_link = drive_file["webViewLink"]

            # Build notes from line items
            notes = _format_items_note(result)
            if result.confidence < 80:
                warning = f"⚠️ Уверенность: {result.confidence}%"
                notes = f"{warning}; {notes}" if notes else warning

            row: list[object] = [
                today_str,
                result.category,
                result.description,
                result.total,
                f'=HYPERLINK("{receipt_link}";"Чек")',
                recorder_name,
                notes,
            ]
            logger.info(
                "Recording receipt expense",
                spreadsheet_id=spreadsheet_id,
                description=result.description,
                amount=result.total,
            )
            await self._sheets_client.append_row(spreadsheet_id, EXPENSES_SHEET, row)
