"""Google Drive API v3 client — folder, upload, and sharing operations."""

from typing import Any, Literal, TypedDict

import io

import stamina

from aiogoogle.excs import HTTPError
from aiohttp import ClientConnectionError

from foreman_expense_bot.services.google_base import BaseGoogleClient, is_retryable

PermissionRole = Literal["reader", "writer", "commenter", "owner"]


class DriveFileResult(TypedDict):
    """Partial Drive File resource returned by create/upload operations."""

    id: str
    name: str
    webViewLink: str


class DriveClient(BaseGoogleClient):
    """Thin async wrapper around Google Drive API v3 via aiogoogle."""

    async def create_folder(
        self, name: str, parent_folder_id: str | None = None
    ) -> DriveFileResult:
        """Create a folder in Google Drive."""
        metadata: dict[str, Any] = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
        if parent_folder_id:
            metadata["parents"] = [parent_folder_id]

        request = self._api.files.create(json=metadata, fields="id,name,webViewLink")
        result: DriveFileResult = await self._execute(request)
        return result

    async def upload_file(
        self, file_bytes: bytes, filename: str, mime_type: str, folder_id: str
    ) -> DriveFileResult:
        """Upload a file from bytes to a Drive folder.

        Retry is on the inner method so that ``BytesIO`` is recreated on each
        attempt — a consumed stream would upload empty data.
        """
        try:
            return await self._upload_file_with_retry(file_bytes, filename, mime_type, folder_id)
        except (HTTPError, ClientConnectionError) as exc:
            self._wrap_google_error(exc, label="Drive upload")

    @stamina.retry(on=is_retryable, attempts=4, wait_initial=1.0, wait_max=30.0)
    async def _upload_file_with_retry(
        self, file_bytes: bytes, filename: str, mime_type: str, folder_id: str
    ) -> DriveFileResult:
        metadata: dict[str, Any] = {"name": filename, "parents": [folder_id]}
        request = self._api.files.create(
            pipe_from=io.BytesIO(file_bytes), json=metadata, fields="id,name,webViewLink"
        )
        request.upload_file_content_type = mime_type
        result: DriveFileResult = await self._aiogoogle.as_user(request)  # type: ignore[no-untyped-call]
        return result

    async def move_file(
        self, file_id: str, destination_folder_id: str, *, source_parent_id: str = "root"
    ) -> None:
        """Move a file from one folder to another by updating its parents."""
        request = self._api.files.update(
            fileId=file_id,
            addParents=destination_folder_id,
            removeParents=source_parent_id,
            fields="id",
        )
        await self._execute(request)

    async def share_file(
        self,
        file_id: str,
        email: str,
        role: PermissionRole = "reader",
        *,
        send_notification: bool = True,
    ) -> dict[str, Any]:
        """Share a file or folder with a user by email."""
        request = self._api.permissions.create(
            fileId=file_id,
            sendNotificationEmail=send_notification,
            json={"type": "user", "role": role, "emailAddress": email},
        )
        result: dict[str, Any] = await self._execute(request)
        return result
