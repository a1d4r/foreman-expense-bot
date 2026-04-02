"""Tests for SpreadsheetLockManager."""

import asyncio

from foreman_expense_bot.services.spreadsheet_lock import SpreadsheetLockManager


def test_same_key_returns_same_lock() -> None:
    manager = SpreadsheetLockManager()
    lock1 = manager.get("sheet_abc")
    lock2 = manager.get("sheet_abc")
    assert lock1 is lock2


def test_different_keys_return_different_locks() -> None:
    manager = SpreadsheetLockManager()
    lock1 = manager.get("sheet_abc")
    lock2 = manager.get("sheet_xyz")
    assert lock1 is not lock2


async def test_lock_serializes_concurrent_access() -> None:
    """Two concurrent writers to the same spreadsheet are serialized."""
    manager = SpreadsheetLockManager()
    order: list[str] = []

    async def writer(name: str, delay: float) -> None:
        async with manager.get("sheet_1"):
            order.append(f"{name}_start")
            await asyncio.sleep(delay)
            order.append(f"{name}_end")

    # Writer A grabs the lock first. Writer B starts concurrently but waits.
    await asyncio.gather(writer("A", 0.05), writer("B", 0.01))

    # A should fully complete before B starts
    assert order == ["A_start", "A_end", "B_start", "B_end"]


async def test_different_spreadsheets_run_concurrently() -> None:
    """Writers to different spreadsheets are NOT serialized."""
    manager = SpreadsheetLockManager()
    order: list[str] = []

    async def writer(name: str, sheet_id: str, delay: float) -> None:
        async with manager.get(sheet_id):
            order.append(f"{name}_start")
            await asyncio.sleep(delay)
            order.append(f"{name}_end")

    await asyncio.gather(writer("A", "sheet_1", 0.05), writer("B", "sheet_2", 0.01))

    # Both start immediately; B finishes first because it's faster
    assert order == ["A_start", "B_start", "B_end", "A_end"]
