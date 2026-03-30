"""Shared fixtures for handler integration tests via Dispatcher.feed_update()."""

from typing import TYPE_CHECKING

import itertools
import uuid

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio

from aiogram import Bot, Dispatcher
from aiogram.enums import MessageOriginType
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import SendMessage
from aiogram.types import (
    CallbackQuery,
    Chat,
    Document,
    Message,
    MessageOriginHiddenUser,
    MessageOriginUser,
    PhotoSize,
    Update,
    User,
)
from dishka import Provider, Scope, make_async_container, provide
from dishka.integrations.aiogram import AiogramProvider, setup_dishka

from foreman_expense_bot.bot.handlers import (
    balance_router,
    expenses_router,
    helpers_router,
    objects_router,
    projects_router,
    start_router,
    transfers_router,
)
from foreman_expense_bot.bot.middlewares.auth import AuthMiddleware
from foreman_expense_bot.models.project import Project, ProjectStatus
from foreman_expense_bot.repositories.helper_repo import HelperRepo
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.services.balance_service import BalanceService
from foreman_expense_bot.services.expense_service import ExpenseService
from foreman_expense_bot.services.llm.model_factory import LLMModels
from foreman_expense_bot.services.project_service import ProjectService
from foreman_expense_bot.services.sheets.client import SheetsClient
from foreman_expense_bot.services.storage.drive import DriveClient
from foreman_expense_bot.services.transfer_service import TransferService
from foreman_expense_bot.types import TelegramId

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from dishka import AsyncContainer

FOREMAN_ID = TelegramId(111_111_111)
HELPER_ID = TelegramId(222_222_222)


class MockProvider(Provider):
    """APP-scoped mocks so tests can access the same instance that handlers receive."""

    @provide(scope=Scope.APP)
    def project_repo(self) -> ProjectRepo:
        return AsyncMock(spec=ProjectRepo)

    @provide(scope=Scope.APP)
    def helper_repo(self) -> HelperRepo:
        return AsyncMock(spec=HelperRepo)

    @provide(scope=Scope.APP)
    def project_service(self) -> ProjectService:
        return AsyncMock(spec=ProjectService)

    @provide(scope=Scope.APP)
    def sheets_client(self) -> SheetsClient:
        return AsyncMock(spec=SheetsClient)

    @provide(scope=Scope.APP)
    def expense_service(self) -> ExpenseService:
        return AsyncMock(spec=ExpenseService)

    @provide(scope=Scope.APP)
    def drive_client(self) -> DriveClient:
        return AsyncMock(spec=DriveClient)

    @provide(scope=Scope.APP)
    def transfer_service(self) -> TransferService:
        return AsyncMock(spec=TransferService)

    @provide(scope=Scope.APP)
    def balance_service(self) -> BalanceService:
        return AsyncMock(spec=BalanceService)

    @provide(scope=Scope.APP)
    def llm_models(self) -> LLMModels:
        return LLMModels(text="test-text-model", vision="test-vision-model")


@pytest_asyncio.fixture
async def container() -> AsyncGenerator[AsyncContainer]:
    c = make_async_container(MockProvider(), AiogramProvider())
    yield c
    await c.close()


@pytest_asyncio.fixture
async def project_repo(container: AsyncContainer) -> AsyncMock:
    return await container.get(ProjectRepo)  # type: ignore[no-any-return]


@pytest_asyncio.fixture
async def helper_repo(container: AsyncContainer) -> AsyncMock:
    return await container.get(HelperRepo)  # type: ignore[no-any-return]


@pytest_asyncio.fixture
async def project_service(container: AsyncContainer) -> AsyncMock:
    return await container.get(ProjectService)  # type: ignore[no-any-return]


@pytest_asyncio.fixture
async def sheets_client(container: AsyncContainer) -> AsyncMock:
    return await container.get(SheetsClient)  # type: ignore[no-any-return]


@pytest_asyncio.fixture
async def expense_service(container: AsyncContainer) -> AsyncMock:
    return await container.get(ExpenseService)  # type: ignore[no-any-return]


@pytest_asyncio.fixture
async def drive_client(container: AsyncContainer) -> AsyncMock:
    return await container.get(DriveClient)  # type: ignore[no-any-return]


@pytest_asyncio.fixture
async def transfer_service(container: AsyncContainer) -> AsyncMock:
    return await container.get(TransferService)  # type: ignore[no-any-return]


@pytest_asyncio.fixture
async def balance_service(container: AsyncContainer) -> AsyncMock:
    return await container.get(BalanceService)  # type: ignore[no-any-return]


@pytest_asyncio.fixture
async def llm_models(container: AsyncContainer) -> LLMModels:
    return await container.get(LLMModels)


@pytest.fixture
def bot() -> AsyncMock:
    mock = AsyncMock(spec=Bot)
    mock.id = 123456
    return mock


@pytest_asyncio.fixture
async def dp(container: AsyncContainer) -> AsyncGenerator[Dispatcher]:
    storage = MemoryStorage()
    d = Dispatcher(storage=storage)

    d.include_router(start_router)
    d.include_router(projects_router)
    d.include_router(objects_router)
    d.include_router(transfers_router)
    d.include_router(helpers_router)
    d.include_router(balance_router)
    d.include_router(expenses_router)

    # Order matters: dishka must run before auth so data["dishka_container"] exists.
    setup_dishka(container=container, router=d, auto_inject=True)

    auth = AuthMiddleware(foreman_telegram_ids={FOREMAN_ID})
    d.update.outer_middleware(auth)

    # auto_inject registers a startup callback — emit it so handlers get wrapped.
    await d.emit_startup()

    yield d

    await d.emit_shutdown()
    # Detach routers so they can be re-attached in the next test.
    start_router._parent_router = None
    projects_router._parent_router = None
    objects_router._parent_router = None
    transfers_router._parent_router = None
    helpers_router._parent_router = None
    balance_router._parent_router = None
    expenses_router._parent_router = None


# ------------------------------------------------------------------
# Helpers for building aiogram Update objects
# ------------------------------------------------------------------

_update_id = itertools.count(1)


def make_user(telegram_id: TelegramId = FOREMAN_ID) -> User:
    return User(id=telegram_id, is_bot=False, first_name="Test")


def make_message_update(text: str = "/start", user: User | None = None) -> Update:
    uid = next(_update_id)
    if user is None:
        user = make_user()
    chat = Chat(id=user.id, type="private")
    message = Message(
        message_id=uid, date=datetime.now(tz=UTC), chat=chat, from_user=user, text=text
    )
    return Update(update_id=uid, message=message)


def make_callback_update(data: str, user: User | None = None) -> Update:
    uid = next(_update_id)
    if user is None:
        user = make_user()
    chat = Chat(id=user.id, type="private")
    message = Message(
        message_id=uid, date=datetime.now(tz=UTC), chat=chat, from_user=user, text="..."
    )
    callback = CallbackQuery(
        id=str(uid), chat_instance=str(uid), from_user=user, data=data, message=message
    )
    return Update(update_id=uid, callback_query=callback)


def make_project(
    address: str = "ул. Ленина, 10",
    client_name: str | None = None,
    client_email: str | None = None,
) -> Project:
    sheet_id = f"sheet_{uuid.uuid4().hex[:8]}"
    return Project(
        id=uuid.uuid4(),
        address=address,
        client_name=client_name,
        client_email=client_email,
        spreadsheet_id=sheet_id,
        spreadsheet_url=f"https://docs.google.com/spreadsheets/d/{sheet_id}",
        drive_folder_id=f"folder_{uuid.uuid4().hex[:8]}",
        receipts_folder_id=f"receipts_{uuid.uuid4().hex[:8]}",
        status=ProjectStatus.active,
    )


def make_photo_update(user: User | None = None) -> tuple[Update, PhotoSize]:
    """Create an Update with a photo message. Returns (Update, PhotoSize)."""
    uid = next(_update_id)
    if user is None:
        user = make_user()
    chat = Chat(id=user.id, type="private")
    photo = PhotoSize(
        file_id=f"photo_file_id_{uid}",
        file_unique_id=f"photo_unique_{uid}",
        width=1280,
        height=960,
        file_size=150_000,
    )
    message = Message(
        message_id=uid, date=datetime.now(tz=UTC), chat=chat, from_user=user, photo=[photo]
    )
    return Update(update_id=uid, message=message), photo


def make_document_update(
    user: User | None = None, mime_type: str = "image/png"
) -> tuple[Update, Document]:
    """Create an Update with a document message. Returns (Update, Document)."""
    uid = next(_update_id)
    if user is None:
        user = make_user()
    chat = Chat(id=user.id, type="private")
    ext = mime_type.rsplit("/", maxsplit=1)[-1].replace("jpeg", "jpg")
    doc = Document(
        file_id=f"doc_file_id_{uid}",
        file_unique_id=f"doc_unique_{uid}",
        file_name=f"receipt_{uid}.{ext}",
        mime_type=mime_type,
        file_size=250_000,
    )
    message = Message(
        message_id=uid, date=datetime.now(tz=UTC), chat=chat, from_user=user, document=doc
    )
    return Update(update_id=uid, message=message), doc


def make_forwarded_message_update(
    from_user: User, forwarded_from: User, text: str = "Hello"
) -> Update:
    """Create an Update with a forwarded message (visible sender). Returns Update."""
    uid = next(_update_id)
    chat = Chat(id=from_user.id, type="private")
    now = datetime.now(tz=UTC)
    origin = MessageOriginUser(type=MessageOriginType.USER, date=now, sender_user=forwarded_from)
    message = Message(
        message_id=uid, date=now, chat=chat, from_user=from_user, text=text, forward_origin=origin
    )
    return Update(update_id=uid, message=message)


def make_forwarded_hidden_update(
    from_user: User, sender_name: str = "Hidden User", text: str = "Hello"
) -> Update:
    """Create an Update with a forwarded message from a user with hidden identity."""
    uid = next(_update_id)
    chat = Chat(id=from_user.id, type="private")
    now = datetime.now(tz=UTC)
    origin = MessageOriginHiddenUser(
        type=MessageOriginType.HIDDEN_USER, date=now, sender_user_name=sender_name
    )
    message = Message(
        message_id=uid, date=now, chat=chat, from_user=from_user, text=text, forward_origin=origin
    )
    return Update(update_id=uid, message=message)


# ------------------------------------------------------------------
# Message assertion helpers
# ------------------------------------------------------------------


def get_all_send_messages(bot: AsyncMock) -> list[SendMessage]:
    """Extract all SendMessage calls from bot mock."""
    return [
        call.args[0]
        for call in bot.call_args_list
        if call.args and isinstance(call.args[0], SendMessage)
    ]


def get_last_send_message(bot: AsyncMock) -> SendMessage:
    """Get the last SendMessage call from bot mock. Asserts at least one exists."""
    msgs = get_all_send_messages(bot)
    assert msgs, "No SendMessage calls found"
    return msgs[-1]


def get_single_send_message(bot: AsyncMock) -> SendMessage:
    """Get the only SendMessage call. Asserts exactly one bot call was made."""
    bot.assert_awaited_once()
    return bot.call_args.args[0]  # type: ignore[no-any-return]
