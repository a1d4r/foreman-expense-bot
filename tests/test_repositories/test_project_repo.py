from typing import TYPE_CHECKING

import uuid

import pytest

from sqlalchemy.exc import IntegrityError, NoResultFound

from foreman_expense_bot.models.project import ProjectStatus
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.types import ProjectId

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

_GOOGLE_DEFAULTS = {
    "spreadsheet_id": "sp-default",
    "spreadsheet_url": "https://docs.google.com/spreadsheets/d/sp-default",
    "drive_folder_id": "folder-default",
    "receipts_folder_id": "receipts-default",
}

_counter = 0


def _unique_google_fields() -> dict[str, str]:
    """Return unique Google resource fields for each test call."""
    global _counter  # noqa: PLW0603
    _counter += 1
    return {
        "spreadsheet_id": f"sp-{_counter}",
        "spreadsheet_url": f"https://docs.google.com/spreadsheets/d/sp-{_counter}",
        "drive_folder_id": f"folder-{_counter}",
        "receipts_folder_id": f"receipts-{_counter}",
    }


@pytest.fixture
def repo(db_session: AsyncSession) -> ProjectRepo:
    return ProjectRepo(db_session)


async def test_create_and_list_active(repo: ProjectRepo) -> None:
    project = await repo.create(address="ул. Ленина, 1", **_unique_google_fields())
    assert project.id is not None
    assert project.address == "ул. Ленина, 1"
    assert project.status == ProjectStatus.active

    active = await repo.list_active()
    assert len(active) == 1
    assert active[0].id == project.id


async def test_create_with_all_fields(repo: ProjectRepo) -> None:
    project = await repo.create(
        address="ул. Строителей, 7",
        client_name="ООО Стройка",
        client_email="info@stroyka.ru",
        spreadsheet_id="sp-abc",
        spreadsheet_url="https://docs.google.com/spreadsheets/d/sp-abc",
        drive_folder_id="folder-xyz",
        receipts_folder_id="receipts-xyz",
    )
    assert project.client_name == "ООО Стройка"
    assert project.client_email == "info@stroyka.ru"
    assert project.spreadsheet_id == "sp-abc"
    assert project.spreadsheet_url == "https://docs.google.com/spreadsheets/d/sp-abc"
    assert project.drive_folder_id == "folder-xyz"
    assert project.receipts_folder_id == "receipts-xyz"

    found = await repo.get_by_id(project.id)
    assert found is not None
    assert found.client_name == "ООО Стройка"


async def test_get_by_id(repo: ProjectRepo) -> None:
    project = await repo.create(address="ул. Мира, 5", **_unique_google_fields())
    found = await repo.get_by_id(project.id)
    assert found is not None
    assert found.address == "ул. Мира, 5"


async def test_get_by_id_not_found(repo: ProjectRepo) -> None:
    result = await repo.get_by_id(ProjectId(uuid.uuid4()))
    assert result is None


async def test_archive(repo: ProjectRepo) -> None:
    project = await repo.create(address="пр. Победы, 10", **_unique_google_fields())
    archived = await repo.archive(project.id)

    assert archived.status == ProjectStatus.archived

    active = await repo.list_active()
    assert len(active) == 0


async def test_get_by_status(repo: ProjectRepo) -> None:
    p1 = await repo.create(address="ул. Ленина, 1", **_unique_google_fields())
    p2 = await repo.create(address="ул. Мира, 5", **_unique_google_fields())
    await repo.archive(p1.id)

    archived = await repo.get_by_status(ProjectStatus.archived)
    assert len(archived) == 1
    assert archived[0].id == p1.id

    active = await repo.get_by_status(ProjectStatus.active)
    assert len(active) == 1
    assert active[0].id == p2.id


async def test_list_active_empty(repo: ProjectRepo) -> None:
    active = await repo.list_active()
    assert active == []


async def test_create_duplicate_spreadsheet_id(repo: ProjectRepo) -> None:
    await repo.create(
        address="ул. Ленина, 1",
        spreadsheet_id="sheet-123",
        spreadsheet_url="https://example.com",
        drive_folder_id="folder-1",
        receipts_folder_id="receipts-1",
    )

    with pytest.raises(IntegrityError):
        await repo.create(
            address="ул. Мира, 5",
            spreadsheet_id="sheet-123",
            spreadsheet_url="https://example.com/2",
            drive_folder_id="folder-2",
            receipts_folder_id="receipts-2",
        )


async def test_archive_not_found(repo: ProjectRepo) -> None:
    with pytest.raises(NoResultFound):
        await repo.archive(ProjectId(uuid.uuid4()))
