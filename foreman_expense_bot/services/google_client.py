"""Google OAuth2 credentials for aiogoogle.

Uses a dedicated Google account with OAuth2 (UserCreds + ClientCreds) instead of
a Service Account. UserCreds holds the refresh_token; aiogoogle auto-refreshes
the access_token on first API call per Aiogoogle instance via ``as_user()``.
"""

from typing import TYPE_CHECKING

from aiogoogle.auth.creds import ClientCreds, UserCreds

if TYPE_CHECKING:
    from foreman_expense_bot.config import Settings

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"  # noqa: S105


def create_user_creds(settings: Settings) -> UserCreds:
    return UserCreds(  # type: ignore[no-untyped-call]  # aiogoogle has no type stubs
        refresh_token=settings.google_refresh_token.get_secret_value(),
        scopes=GOOGLE_SCOPES,
        token_uri=GOOGLE_TOKEN_URI,
    )


def create_client_creds(settings: Settings) -> ClientCreds:
    return ClientCreds(  # type: ignore[no-untyped-call]  # aiogoogle has no type stubs
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret.get_secret_value(),
        scopes=GOOGLE_SCOPES,
    )
