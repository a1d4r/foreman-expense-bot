"""Tests for DriveClient — folder, upload, and sharing operations via Drive API v3."""

from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock

import pytest
import stamina

from aiogoogle.excs import HTTPError

from foreman_expense_bot.services.google_errors import GoogleAPIError
from foreman_expense_bot.services.storage.drive import DriveClient


@pytest.fixture(autouse=True)
def _disable_retries() -> Iterator[None]:
    """Single attempt, no backoff delays — fail fast in tests."""
    with stamina.set_testing(True, attempts=1):
        yield


@pytest.fixture
def mock_api() -> MagicMock:
    """Fake GoogleAPI object (normally returned by discover('drive', 'v3'))."""
    api = MagicMock()
    api.files.create = MagicMock(return_value=MagicMock(name="files_create_req"))
    api.files.update = MagicMock(return_value=MagicMock(name="files_update_req"))
    api.permissions.create = MagicMock(return_value="permissions_create_req")
    return api


@pytest.fixture
def aiogoogle() -> AsyncMock:
    """Mocked Aiogoogle instance."""
    ag = AsyncMock()
    ag.as_user = AsyncMock(return_value={})
    return ag


@pytest.fixture
def client(aiogoogle: AsyncMock, mock_api: MagicMock) -> DriveClient:
    return DriveClient(aiogoogle, mock_api)


def _make_http_error(status_code: int) -> HTTPError:
    res = MagicMock()
    res.status_code = status_code
    return HTTPError(f"HTTP {status_code}", res=res)


# --- create_folder ---


async def test_create_folder(
    client: DriveClient, aiogoogle: AsyncMock, mock_api: MagicMock
) -> None:
    aiogoogle.as_user.return_value = {
        "id": "folder_123",
        "name": "Чеки",
        "webViewLink": "https://drive.google.com/drive/folders/folder_123",
    }

    result = await client.create_folder("Чеки")

    assert result["id"] == "folder_123"
    assert result["name"] == "Чеки"
    mock_api.files.create.assert_called_once()
    call_kwargs = mock_api.files.create.call_args.kwargs
    assert call_kwargs["json"]["name"] == "Чеки"
    assert call_kwargs["json"]["mimeType"] == "application/vnd.google-apps.folder"
    assert "parents" not in call_kwargs["json"]
    assert call_kwargs["fields"] == "id,name,webViewLink"


async def test_create_folder_with_parent(
    client: DriveClient, aiogoogle: AsyncMock, mock_api: MagicMock
) -> None:
    aiogoogle.as_user.return_value = {
        "id": "subfolder_456",
        "name": "Подпапка",
        "webViewLink": "https://drive.google.com/drive/folders/subfolder_456",
    }

    await client.create_folder("Подпапка", parent_folder_id="parent_789")

    call_kwargs = mock_api.files.create.call_args.kwargs
    assert call_kwargs["json"]["parents"] == ["parent_789"]


# --- upload_file ---


async def test_upload_file(client: DriveClient, aiogoogle: AsyncMock, mock_api: MagicMock) -> None:
    aiogoogle.as_user.return_value = {
        "id": "file_abc",
        "name": "2026-03-29_Плитка_45000.jpg",
        "webViewLink": "https://drive.google.com/file/d/file_abc/view",
    }

    result = await client.upload_file(
        file_bytes=b"\xff\xd8\xff\xe0fake_jpeg",
        filename="2026-03-29_Плитка_45000.jpg",
        mime_type="image/jpeg",
        folder_id="folder_123",
    )

    assert result["id"] == "file_abc"
    mock_api.files.create.assert_called_once()
    call_kwargs = mock_api.files.create.call_args.kwargs
    assert call_kwargs["json"]["name"] == "2026-03-29_Плитка_45000.jpg"
    assert call_kwargs["json"]["parents"] == ["folder_123"]
    assert call_kwargs["fields"] == "id,name,webViewLink"
    pipe_from = call_kwargs["pipe_from"]
    assert pipe_from.read() == b"\xff\xd8\xff\xe0fake_jpeg"


async def test_upload_file_sets_content_type(
    client: DriveClient, aiogoogle: AsyncMock, mock_api: MagicMock
) -> None:
    aiogoogle.as_user.return_value = {
        "id": "f1",
        "name": "receipt.pdf",
        "webViewLink": "https://drive.google.com/file/d/f1/view",
    }
    await client.upload_file(
        file_bytes=b"%PDF-1.4",
        filename="receipt.pdf",
        mime_type="application/pdf",
        folder_id="folder_123",
    )

    request_obj = mock_api.files.create.return_value
    assert request_obj.upload_file_content_type == "application/pdf"


async def test_upload_retry_recreates_bytesio(aiogoogle: AsyncMock, mock_api: MagicMock) -> None:
    """BytesIO must be fresh on each retry — a consumed stream would upload empty data."""
    with stamina.set_testing(True, attempts=4):
        aiogoogle.as_user = AsyncMock(
            side_effect=[
                _make_http_error(502),
                {
                    "id": "uploaded_ok",
                    "name": "retry.jpg",
                    "webViewLink": "https://drive.google.com/file/d/uploaded_ok/view",
                },
            ]
        )
        drive = DriveClient(aiogoogle, mock_api)

        result = await drive.upload_file(
            file_bytes=b"retry_payload",
            filename="retry.jpg",
            mime_type="image/jpeg",
            folder_id="folder_1",
        )

    assert result["id"] == "uploaded_ok"
    assert aiogoogle.as_user.call_count == 2
    # Both attempts should have received a fresh BytesIO with full content
    for call in mock_api.files.create.call_args_list:
        pipe_from = call.kwargs["pipe_from"]
        assert pipe_from.read() == b"retry_payload"


# --- move_file ---


async def test_move_file(client: DriveClient, aiogoogle: AsyncMock, mock_api: MagicMock) -> None:
    aiogoogle.as_user.return_value = {"id": "file_abc"}

    await client.move_file("file_abc", "dest_folder_id")

    mock_api.files.update.assert_called_once()
    call_kwargs = mock_api.files.update.call_args.kwargs
    assert call_kwargs["fileId"] == "file_abc"
    assert call_kwargs["addParents"] == "dest_folder_id"
    assert call_kwargs["removeParents"] == "root"
    assert call_kwargs["fields"] == "id"


# --- share_file ---


async def test_share_file(client: DriveClient, aiogoogle: AsyncMock, mock_api: MagicMock) -> None:
    aiogoogle.as_user.return_value = {"id": "perm_1", "role": "reader"}

    result = await client.share_file("file_abc", "client@example.com")

    assert result["role"] == "reader"
    mock_api.permissions.create.assert_called_once()
    call_kwargs = mock_api.permissions.create.call_args.kwargs
    assert call_kwargs["fileId"] == "file_abc"
    assert call_kwargs["sendNotificationEmail"] is True
    assert call_kwargs["json"] == {
        "type": "user",
        "role": "reader",
        "emailAddress": "client@example.com",
    }


async def test_share_file_writer_no_notification(client: DriveClient, mock_api: MagicMock) -> None:
    await client.share_file(
        "file_abc", "editor@example.com", role="writer", send_notification=False
    )

    call_kwargs = mock_api.permissions.create.call_args.kwargs
    assert call_kwargs["json"]["role"] == "writer"
    assert call_kwargs["sendNotificationEmail"] is False


# --- error wrapping ---


async def test_upload_file_wraps_http_error(aiogoogle: AsyncMock, mock_api: MagicMock) -> None:
    """upload_file wraps HTTPError in GoogleAPIError after retries."""
    aiogoogle.as_user = AsyncMock(side_effect=_make_http_error(500))
    drive = DriveClient(aiogoogle, mock_api)

    with pytest.raises(GoogleAPIError) as exc_info:
        await drive.upload_file(b"data", "f.jpg", "image/jpeg", "folder_1")

    assert exc_info.value.status_code == 500


async def test_create_folder_wraps_http_error(client: DriveClient, aiogoogle: AsyncMock) -> None:
    """create_folder uses _execute, which wraps errors in GoogleAPIError."""
    aiogoogle.as_user = AsyncMock(side_effect=_make_http_error(403))
    with pytest.raises(GoogleAPIError) as exc_info:
        await client.create_folder("test")

    assert exc_info.value.status_code == 403
