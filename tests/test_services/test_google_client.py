"""Tests for Google client: OAuth2 UserCreds and ClientCreds creation."""

from typing import TYPE_CHECKING

from aiogoogle.client import Aiogoogle

from foreman_expense_bot.services.google_client import (
    GOOGLE_SCOPES,
    GOOGLE_TOKEN_URI,
    create_client_creds,
    create_user_creds,
)

if TYPE_CHECKING:
    from foreman_expense_bot.config import Settings


class TestCreateUserCreds:
    def test_refresh_token(self, settings: Settings) -> None:
        creds = create_user_creds(settings)
        assert creds["refresh_token"] == "fake-refresh-token"  # noqa: S105

    def test_scopes(self, settings: Settings) -> None:
        creds = create_user_creds(settings)
        assert creds["scopes"] == GOOGLE_SCOPES

    def test_token_uri(self, settings: Settings) -> None:
        creds = create_user_creds(settings)
        assert creds["token_uri"] == GOOGLE_TOKEN_URI

    def test_no_access_token_initially(self, settings: Settings) -> None:
        creds = create_user_creds(settings)
        assert creds["access_token"] is None


class TestCreateClientCreds:
    def test_client_id(self, settings: Settings) -> None:
        creds = create_client_creds(settings)
        assert creds["client_id"] == "fake-client-id.apps.googleusercontent.com"

    def test_client_secret(self, settings: Settings) -> None:
        creds = create_client_creds(settings)
        assert creds["client_secret"] == "fake-client-secret"  # noqa: S105

    def test_scopes(self, settings: Settings) -> None:
        creds = create_client_creds(settings)
        assert creds["scopes"] == GOOGLE_SCOPES


class TestAiogoogleInitialization:
    async def test_aiogoogle_accepts_oauth2_creds(self, settings: Settings) -> None:
        user_creds = create_user_creds(settings)
        client_creds = create_client_creds(settings)

        async with Aiogoogle(user_creds=user_creds, client_creds=client_creds) as aio:
            assert aio.user_creds is not None
            assert aio.client_creds is not None


class TestGoogleScopes:
    def test_includes_spreadsheets(self) -> None:
        assert "https://www.googleapis.com/auth/spreadsheets" in GOOGLE_SCOPES

    def test_includes_drive(self) -> None:
        assert "https://www.googleapis.com/auth/drive" in GOOGLE_SCOPES
