from collections.abc import AsyncIterator

from aiogoogle.auth.creds import ServiceAccountCreds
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
from foreman_expense_bot.services.google_client import create_service_account_creds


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
        async with factory() as session:
            yield session


class GoogleProvider(Provider):
    @provide(scope=Scope.APP)
    def get_service_account_creds(self, settings: Settings) -> ServiceAccountCreds:
        return create_service_account_creds(settings.google_service_account_file)

    @provide(scope=Scope.REQUEST)
    async def get_aiogoogle(self, creds: ServiceAccountCreds) -> AsyncIterator[Aiogoogle]:
        async with Aiogoogle(service_account_creds=creds) as aiogoogle:
            yield aiogoogle


class RepositoryProvider(Provider):
    scope = Scope.REQUEST

    project_repo = provide(ProjectRepo)
    helper_repo = provide(HelperRepo)
