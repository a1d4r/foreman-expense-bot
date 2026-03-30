from typing import TYPE_CHECKING

import uuid

import pytest

from foreman_expense_bot.repositories.exceptions import (
    HelperAlreadyActiveError,
    HelperNotFoundError,
)
from foreman_expense_bot.repositories.helper_repo import HelperRepo
from foreman_expense_bot.types import HelperId, TelegramId

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


@pytest.fixture
def repo(db_session: AsyncSession) -> HelperRepo:
    return HelperRepo(db_session)


async def test_add_and_list_active(repo: HelperRepo) -> None:
    helper = await repo.add(telegram_id=TelegramId(111), username="ivan", display_name="Иван")
    assert helper.id is not None
    assert helper.telegram_id == TelegramId(111)
    assert helper.username == "ivan"
    assert helper.revoked_at is None

    active = await repo.list_active()
    assert len(active) == 1
    assert active[0].id == helper.id


async def test_add_and_revoke(repo: HelperRepo) -> None:
    helper = await repo.add(telegram_id=TelegramId(222), username="petr")
    revoked = await repo.revoke(helper.id)

    assert revoked.revoked_at is not None

    active = await repo.list_active()
    assert len(active) == 0


async def test_reactivation(repo: HelperRepo) -> None:
    helper = await repo.add(
        telegram_id=TelegramId(333), username="old_name", display_name="Старое"
    )
    await repo.revoke(helper.id)

    reactivated = await repo.add(
        telegram_id=TelegramId(333), username="new_name", display_name="Новое"
    )

    assert reactivated.id == helper.id
    assert reactivated.revoked_at is None
    assert reactivated.username == "new_name"
    assert reactivated.display_name == "Новое"


async def test_get_active_by_telegram_id(repo: HelperRepo) -> None:
    await repo.add(telegram_id=TelegramId(444), username="anna")
    found = await repo.get_active_by_telegram_id(telegram_id=TelegramId(444))
    assert found is not None
    assert found.username == "anna"


async def test_get_active_by_telegram_id_revoked(repo: HelperRepo) -> None:
    helper = await repo.add(telegram_id=TelegramId(555))
    await repo.revoke(helper.id)

    result = await repo.get_active_by_telegram_id(telegram_id=TelegramId(555))
    assert result is None


async def test_revoke_already_revoked_idempotent(repo: HelperRepo) -> None:
    helper = await repo.add(telegram_id=TelegramId(666))
    revoked1 = await repo.revoke(helper.id)
    first_revoked_at = revoked1.revoked_at

    revoked2 = await repo.revoke(helper.id)
    assert revoked2.revoked_at == first_revoked_at


async def test_add_duplicate_active(repo: HelperRepo) -> None:
    await repo.add(telegram_id=TelegramId(777), username="dup")

    with pytest.raises(HelperAlreadyActiveError):
        await repo.add(telegram_id=TelegramId(777), username="dup2")


async def test_get_active_by_telegram_id_not_found(repo: HelperRepo) -> None:
    result = await repo.get_active_by_telegram_id(telegram_id=TelegramId(999999))
    assert result is None


async def test_list_active_empty(repo: HelperRepo) -> None:
    active = await repo.list_active()
    assert active == []


async def test_revoke_not_found(repo: HelperRepo) -> None:
    with pytest.raises(HelperNotFoundError):
        await repo.revoke(HelperId(uuid.uuid4()))
