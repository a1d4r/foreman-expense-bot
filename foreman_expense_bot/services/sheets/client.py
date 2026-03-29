"""Google Sheets API v4 client — CRUD wrapper over aiogoogle."""

from typing import Any

import stamina

from aiogoogle.client import Aiogoogle
from aiogoogle.excs import HTTPError
from aiogoogle.resource import GoogleAPI
from aiohttp import ClientConnectionError


def _is_retryable(exc: Exception) -> bool:
    return isinstance(exc, ClientConnectionError) or (
        isinstance(exc, HTTPError)
        and getattr(exc.res, "status_code", 0) in {429, 500, 502, 503, 504}
    )


class SheetsClient:
    """Thin async wrapper around Google Sheets API v4 via aiogoogle."""

    def __init__(self, aiogoogle: Aiogoogle, sheets_api: GoogleAPI) -> None:
        self._aiogoogle = aiogoogle
        self._api = sheets_api

    @stamina.retry(on=_is_retryable, attempts=4, wait_initial=1.0, wait_max=30.0)
    async def _execute(self, request: Any) -> Any:
        return await self._aiogoogle.as_user(request)  # type: ignore[no-untyped-call]

    async def create_spreadsheet(
        self, title: str, sheet_titles: list[str] | None = None
    ) -> dict[str, Any]:
        """Create a new spreadsheet, optionally with named sheets."""
        body: dict[str, Any] = {"properties": {"title": title}}
        if sheet_titles:
            body["sheets"] = [{"properties": {"title": t}} for t in sheet_titles]
        request = self._api.spreadsheets.create(json=body)
        result: dict[str, Any] = await self._execute(request)
        return result

    async def append_row(
        self, spreadsheet_id: str, sheet_name: str, values: list[Any]
    ) -> dict[str, Any]:
        """Append a single row to *sheet_name*. Dates are parsed via USER_ENTERED."""
        range_ = f"{sheet_name}!A1"
        request = self._api.spreadsheets.values.append(
            spreadsheetId=spreadsheet_id,
            range=range_,
            valueInputOption="USER_ENTERED",
            json={"range": range_, "values": [values]},
        )
        result: dict[str, Any] = await self._execute(request)
        return result

    async def update_values(
        self, spreadsheet_id: str, range_: str, values: list[list[Any]]
    ) -> dict[str, Any]:
        """Write *values* to a specific *range_* (A1 notation)."""
        request = self._api.spreadsheets.values.update(
            spreadsheetId=spreadsheet_id,
            range=range_,
            valueInputOption="USER_ENTERED",
            json={"range": range_, "values": values},
        )
        result: dict[str, Any] = await self._execute(request)
        return result

    async def get_values(self, spreadsheet_id: str, range_: str) -> list[list[Any]]:
        """Read values from *range_* (A1 notation). Returns empty list for empty range."""
        request = self._api.spreadsheets.values.get(spreadsheetId=spreadsheet_id, range=range_)
        response: dict[str, Any] = await self._execute(request)
        values: list[list[Any]] = response.get("values", [])
        return values

    async def batch_update(
        self, spreadsheet_id: str, requests: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Send a batch of update requests (formatting, formulas, etc.)."""
        request = self._api.spreadsheets.batchUpdate(
            spreadsheetId=spreadsheet_id, json={"requests": requests}
        )
        result: dict[str, Any] = await self._execute(request)
        return result
