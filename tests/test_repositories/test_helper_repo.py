from typing import TYPE_CHECKING

import uuid

import pytest

from sqlalchemy.exc import IntegrityError, NoResultFound

from foreman_expense_bot.repositories.helper_repo import (
    add_helper,
    get_active_helper_by_telegram_id,
    list_active_helpers,
    revoke_helper,
)
from foreman_expense_bot.types import HelperId, TelegramId

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


async def test_add_and_list_active(db_session: AsyncSession) -> None:
    helper = await add_helper(
        db_session, telegram_id=TelegramId(111), username="ivan", display_name="Иван"
    )
    assert helper.id is not None
    assert helper.telegram_id == TelegramId(111)
    assert helper.username == "ivan"
    assert helper.revoked_at is None

    active = await list_active_helpers(db_session)
    assert len(active) == 1
    assert active[0].id == helper.id


async def test_add_and_revoke(db_session: AsyncSession) -> None:
    helper = await add_helper(db_session, telegram_id=TelegramId(222), username="petr")
    revoked = await revoke_helper(db_session, helper.id)

    assert revoked.revoked_at is not None

    active = await list_active_helpers(db_session)
    assert len(active) == 0


async def test_reactivation(db_session: AsyncSession) -> None:
    helper = await add_helper(
        db_session, telegram_id=TelegramId(333), username="old_name", display_name="Старое"
    )
    await revoke_helper(db_session, helper.id)

    reactivated = await add_helper(
        db_session, telegram_id=TelegramId(333), username="new_name", display_name="Новое"
    )

    assert reactivated.id == helper.id
    assert reactivated.revoked_at is None
    assert reactivated.username == "new_name"
    assert reactivated.display_name == "Новое"


async def test_get_active_by_telegram_id(db_session: AsyncSession) -> None:
    await add_helper(db_session, telegram_id=TelegramId(444), username="anna")
    found = await get_active_helper_by_telegram_id(db_session, telegram_id=TelegramId(444))
    assert found is not None
    assert found.username == "anna"


async def test_get_active_by_telegram_id_revoked(db_session: AsyncSession) -> None:
    helper = await add_helper(db_session, telegram_id=TelegramId(555))
    await revoke_helper(db_session, helper.id)

    result = await get_active_helper_by_telegram_id(db_session, telegram_id=TelegramId(555))
    assert result is None


async def test_revoke_already_revoked_idempotent(db_session: AsyncSession) -> None:
    helper = await add_helper(db_session, telegram_id=TelegramId(666))
    revoked1 = await revoke_helper(db_session, helper.id)
    first_revoked_at = revoked1.revoked_at

    revoked2 = await revoke_helper(db_session, helper.id)
    assert revoked2.revoked_at == first_revoked_at


async def test_add_duplicate_active(db_session: AsyncSession) -> None:
    await add_helper(db_session, telegram_id=TelegramId(777), username="dup")

    with pytest.raises(IntegrityError):
        await add_helper(db_session, telegram_id=TelegramId(777), username="dup2")


async def test_get_active_by_telegram_id_not_found(db_session: AsyncSession) -> None:
    result = await get_active_helper_by_telegram_id(db_session, telegram_id=TelegramId(999999))
    assert result is None


async def test_list_active_empty(db_session: AsyncSession) -> None:
    active = await list_active_helpers(db_session)
    assert active == []


async def test_revoke_not_found(db_session: AsyncSession) -> None:
    with pytest.raises(NoResultFound):
        await revoke_helper(db_session, HelperId(uuid.uuid4()))
