"""Unit tests for ProjectService.create_project() orchestration."""

from typing import TYPE_CHECKING

import uuid

from unittest.mock import AsyncMock, patch

import pytest

from foreman_expense_bot.models.project import Project, ProjectStatus
from foreman_expense_bot.services.project_service import ProjectService
from foreman_expense_bot.services.sheets.project_spreadsheet import SpreadsheetInfo

if TYPE_CHECKING:
    from foreman_expense_bot.config import Settings
    from foreman_expense_bot.services.storage.drive import DriveFileResult

SPREADSHEET_ID = "spreadsheet-abc"
SPREADSHEET_URL = "https://docs.google.com/spreadsheets/d/spreadsheet-abc"

PROJECT_FOLDER: DriveFileResult = {
    "id": "project-folder-id",
    "name": "ул. Ленина, 10",
    "webViewLink": "https://drive.google.com/drive/folders/project-folder-id",
}

RECEIPTS_FOLDER: DriveFileResult = {
    "id": "receipts-folder-id",
    "name": "Чеки",
    "webViewLink": "https://drive.google.com/drive/folders/receipts-folder-id",
}


@pytest.fixture
def project_repo() -> AsyncMock:
    repo = AsyncMock()
    repo.create.return_value = Project(
        id=uuid.uuid4(),
        address="ул. Ленина, 10",
        client_name="Иванов",
        client_email="iv@mail.ru",
        spreadsheet_id=SPREADSHEET_ID,
        spreadsheet_url=SPREADSHEET_URL,
        drive_folder_id=PROJECT_FOLDER["id"],
        receipts_folder_id=RECEIPTS_FOLDER["id"],
        status=ProjectStatus.active,
    )
    return repo


@pytest.fixture
def sheets_client() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def drive_client() -> AsyncMock:
    client = AsyncMock()
    client.create_folder.side_effect = [PROJECT_FOLDER, RECEIPTS_FOLDER]
    client.move_file.return_value = None
    client.share_file.return_value = {"id": "perm-1"}
    return client


@pytest.fixture
def service(
    project_repo: AsyncMock, sheets_client: AsyncMock, drive_client: AsyncMock, settings: Settings
) -> ProjectService:
    return ProjectService(
        project_repo=project_repo,
        sheets_client=sheets_client,
        drive_client=drive_client,
        settings=settings,
    )


async def test_create_project_full_flow(
    service: ProjectService,
    settings: Settings,
    drive_client: AsyncMock,
    sheets_client: AsyncMock,
    project_repo: AsyncMock,
) -> None:
    """Happy path: project folder + spreadsheet + move + receipts + share + DB."""
    root_folder_id = settings.google_drive_root_folder_id
    spreadsheet_info = SpreadsheetInfo(
        spreadsheet_id=SPREADSHEET_ID, spreadsheet_url=SPREADSHEET_URL
    )

    with patch(
        "foreman_expense_bot.services.project_service.create_project_spreadsheet",
        return_value=spreadsheet_info,
    ) as mock_create_ss:
        project = await service.create_project(
            address="ул. Ленина, 10", client_name="Иванов", client_email="iv@mail.ru"
        )

    # 1. Project folder created under root
    assert drive_client.create_folder.call_args_list[0].args == ("ул. Ленина, 10", root_folder_id)

    # 2. Spreadsheet created
    mock_create_ss.assert_awaited_once_with(sheets_client, title="Расходы - ул. Ленина, 10")

    # 3. Spreadsheet moved into project folder
    drive_client.move_file.assert_awaited_once_with(SPREADSHEET_ID, PROJECT_FOLDER["id"])

    # 4. Receipts folder created inside project folder
    assert drive_client.create_folder.call_args_list[1].args == ("Чеки", PROJECT_FOLDER["id"])

    # 5. Share: folder (no notification) + spreadsheet (with notification)
    share_calls = drive_client.share_file.call_args_list
    assert len(share_calls) == 2

    # Folder share — no notification
    assert share_calls[0].args == (PROJECT_FOLDER["id"], "iv@mail.ru", "reader")
    assert share_calls[0].kwargs == {"send_notification": False}

    # Spreadsheet share — with notification
    assert share_calls[1].args == (SPREADSHEET_ID, "iv@mail.ru", "reader")
    assert share_calls[1].kwargs == {"send_notification": True}

    # 6. DB record
    project_repo.create.assert_awaited_once_with(
        address="ул. Ленина, 10",
        client_name="Иванов",
        client_email="iv@mail.ru",
        spreadsheet_id=SPREADSHEET_ID,
        spreadsheet_url=SPREADSHEET_URL,
        drive_folder_id=PROJECT_FOLDER["id"],
        receipts_folder_id=RECEIPTS_FOLDER["id"],
    )

    assert project.drive_folder_id == PROJECT_FOLDER["id"]
    assert project.receipts_folder_id == RECEIPTS_FOLDER["id"]


async def test_create_project_without_email(
    service: ProjectService, drive_client: AsyncMock, project_repo: AsyncMock
) -> None:
    """Without client_email, no sharing happens."""
    spreadsheet_info = SpreadsheetInfo(
        spreadsheet_id=SPREADSHEET_ID, spreadsheet_url=SPREADSHEET_URL
    )

    with patch(
        "foreman_expense_bot.services.project_service.create_project_spreadsheet",
        return_value=spreadsheet_info,
    ):
        await service.create_project(address="ул. Пушкина, 5")

    # No share calls
    drive_client.share_file.assert_not_awaited()

    # DB record created without email
    project_repo.create.assert_awaited_once()
    call_kwargs = project_repo.create.call_args.kwargs
    assert call_kwargs["client_email"] is None
    assert call_kwargs["drive_folder_id"] == PROJECT_FOLDER["id"]
    assert call_kwargs["receipts_folder_id"] == RECEIPTS_FOLDER["id"]


async def test_create_project_drive_error_no_db_record(
    service: ProjectService, drive_client: AsyncMock, project_repo: AsyncMock
) -> None:
    """If Drive folder creation fails, no DB record is created."""
    drive_client.create_folder.side_effect = RuntimeError("Drive API error")

    with pytest.raises(RuntimeError, match="Drive API error"):
        await service.create_project(address="ул. Тестовая, 1")

    project_repo.create.assert_not_awaited()


async def test_create_project_spreadsheet_error_no_db_record(
    service: ProjectService, drive_client: AsyncMock, project_repo: AsyncMock
) -> None:
    """If spreadsheet creation fails (step 2), no DB record is created."""
    with (
        patch(
            "foreman_expense_bot.services.project_service.create_project_spreadsheet",
            side_effect=RuntimeError("Sheets API error"),
        ),
        pytest.raises(RuntimeError, match="Sheets API error"),
    ):
        await service.create_project(address="ул. Тестовая, 1")

    # Folder was created (step 1), but DB record should not exist
    drive_client.create_folder.assert_awaited_once()
    project_repo.create.assert_not_awaited()


async def test_create_project_move_error_no_db_record(
    service: ProjectService, drive_client: AsyncMock, project_repo: AsyncMock
) -> None:
    """If move_file fails (step 3), no DB record is created."""
    spreadsheet_info = SpreadsheetInfo(
        spreadsheet_id=SPREADSHEET_ID, spreadsheet_url=SPREADSHEET_URL
    )
    drive_client.move_file.side_effect = RuntimeError("Move failed")

    with (
        patch(
            "foreman_expense_bot.services.project_service.create_project_spreadsheet",
            return_value=spreadsheet_info,
        ),
        pytest.raises(RuntimeError, match="Move failed"),
    ):
        await service.create_project(address="ул. Тестовая, 1")

    # Folder + spreadsheet created, but DB record should not exist
    drive_client.create_folder.assert_awaited_once()
    drive_client.move_file.assert_awaited_once()
    project_repo.create.assert_not_awaited()
