"""Per-spreadsheet lock manager for serializing concurrent writes."""

import asyncio

from collections import defaultdict


class SpreadsheetLockManager:
    """Manages per-spreadsheet ``asyncio.Lock`` instances.

    Ensures that concurrent writes to the same spreadsheet are serialized,
    preventing race conditions (e.g. in ``TransferService`` where
    ``get_values`` + ``append_row`` is not atomic).

    Intended as a singleton at APP scope via dishka.
    """

    def __init__(self) -> None:
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    def get(self, spreadsheet_id: str) -> asyncio.Lock:
        """Return the lock for *spreadsheet_id*, creating it on first access."""
        return self._locks[spreadsheet_id]
