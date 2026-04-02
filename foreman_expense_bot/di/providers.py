from collections.abc import AsyncIterator

from aiogoogle.auth.creds import ClientCreds, UserCreds
from aiogoogle.client import Aiogoogle
from dishka import Provider, Scope, from_context, provide
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from foreman_expense_bot.config import Settings
from foreman_expense_bot.repositories.helper_repo import HelperRepo
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.services.balance_service import BalanceService
from foreman_expense_bot.services.expense_service import ExpenseService
from foreman_expense_bot.services.google_base import discover_cached
from foreman_expense_bot.services.google_client import create_client_creds, create_user_creds
from foreman_expense_bot.services.llm.model_factory import LLMModels, create_llm_models
from foreman_expense_bot.services.project_service import ProjectService
from foreman_expense_bot.services.sheets.client import SheetsClient
from foreman_expense_bot.services.spreadsheet_lock import SpreadsheetLockManager
from foreman_expense_bot.services.storage.drive import DriveClient
from foreman_expense_bot.services.transfer_service import TransferService


class ConfigProvider(Provider):
    settings = from_context(provides=Settings, scope=Scope.APP)


class DatabaseProvider(Provider):
    @provide(scope=Scope.APP)
    async def get_engine(self, settings: Settings) -> AsyncIterator[AsyncEngine]:
        engine = create_async_engine(
            settings.database_url, pool_size=20, max_overflow=10, pool_pre_ping=True
        )
        yield engine
        await engine.dispose()

    @provide(scope=Scope.APP)
    def get_session_factory(self, engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
        return async_sessionmaker(bind=engine, expire_on_commit=False)

    @provide(scope=Scope.REQUEST)
    async def get_session(
        self, factory: async_sessionmaker[AsyncSession]
    ) -> AsyncIterator[AsyncSession]:
        async with factory.begin() as session:
            yield session


class GoogleProvider(Provider):
    @provide(scope=Scope.APP)
    def get_user_creds(self, settings: Settings) -> UserCreds:
        return create_user_creds(settings)

    @provide(scope=Scope.APP)
    def get_client_creds(self, settings: Settings) -> ClientCreds:
        return create_client_creds(settings)

    @provide(scope=Scope.REQUEST)
    async def get_aiogoogle(
        self, user_creds: UserCreds, client_creds: ClientCreds
    ) -> AsyncIterator[Aiogoogle]:
        async with Aiogoogle(user_creds=user_creds, client_creds=client_creds) as aiogoogle:
            yield aiogoogle


class LLMProvider(Provider):
    @provide(scope=Scope.APP)
    def get_llm_models(self, settings: Settings) -> LLMModels:
        return create_llm_models(settings)


class RepositoryProvider(Provider):
    scope = Scope.REQUEST

    project_repo = provide(ProjectRepo)
    helper_repo = provide(HelperRepo)


class LockProvider(Provider):
    scope = Scope.APP

    spreadsheet_lock_manager = provide(SpreadsheetLockManager)


class ServiceProvider(Provider):
    scope = Scope.REQUEST

    project_service = provide(ProjectService)
    expense_service = provide(ExpenseService)
    transfer_service = provide(TransferService)
    balance_service = provide(BalanceService)

    @provide
    async def get_sheets_client(self, aiogoogle: Aiogoogle) -> SheetsClient:
        sheets_api = await discover_cached(aiogoogle, "sheets", "v4")
        return SheetsClient(aiogoogle, sheets_api)

    @provide
    async def get_drive_client(self, aiogoogle: Aiogoogle) -> DriveClient:
        drive_api = await discover_cached(aiogoogle, "drive", "v3")
        return DriveClient(aiogoogle, drive_api)
