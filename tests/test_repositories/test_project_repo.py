from typing import TYPE_CHECKING

import uuid

import pytest

from sqlalchemy.exc import IntegrityError, NoResultFound

from foreman_expense_bot.models.project import ProjectStatus
from foreman_expense_bot.repositories.project_repo import (
    archive_project,
    create_project,
    get_project_by_id,
    get_projects_by_status,
    list_active_projects,
)
from foreman_expense_bot.types import ProjectId

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


async def test_create_and_list_active(db_session: AsyncSession) -> None:
    project = await create_project(db_session, address="ул. Ленина, 1")
    assert project.id is not None
    assert project.address == "ул. Ленина, 1"
    assert project.status == ProjectStatus.active

    active = await list_active_projects(db_session)
    assert len(active) == 1
    assert active[0].id == project.id


async def test_create_with_all_fields(db_session: AsyncSession) -> None:
    project = await create_project(
        db_session,
        address="ул. Строителей, 7",
        client_name="ООО Стройка",
        client_email="info@stroyka.ru",
        spreadsheet_id="sp-abc",
        spreadsheet_url="https://docs.google.com/spreadsheets/d/sp-abc",
        drive_folder_id="folder-xyz",
    )
    assert project.client_name == "ООО Стройка"
    assert project.client_email == "info@stroyka.ru"
    assert project.spreadsheet_id == "sp-abc"
    assert project.spreadsheet_url == "https://docs.google.com/spreadsheets/d/sp-abc"
    assert project.drive_folder_id == "folder-xyz"

    found = await get_project_by_id(db_session, project.id)
    assert found is not None
    assert found.client_name == "ООО Стройка"


async def test_get_by_id(db_session: AsyncSession) -> None:
    project = await create_project(db_session, address="ул. Мира, 5")
    found = await get_project_by_id(db_session, project.id)
    assert found is not None
    assert found.address == "ул. Мира, 5"


async def test_get_by_id_not_found(db_session: AsyncSession) -> None:
    result = await get_project_by_id(db_session, ProjectId(uuid.uuid4()))
    assert result is None


async def test_archive(db_session: AsyncSession) -> None:
    project = await create_project(db_session, address="пр. Победы, 10")
    archived = await archive_project(db_session, project.id)

    assert archived.status == ProjectStatus.archived

    active = await list_active_projects(db_session)
    assert len(active) == 0


async def test_get_by_status(db_session: AsyncSession) -> None:
    p1 = await create_project(db_session, address="ул. Ленина, 1")
    p2 = await create_project(db_session, address="ул. Мира, 5")
    await archive_project(db_session, p1.id)

    archived = await get_projects_by_status(db_session, ProjectStatus.archived)
    assert len(archived) == 1
    assert archived[0].id == p1.id

    active = await get_projects_by_status(db_session, ProjectStatus.active)
    assert len(active) == 1
    assert active[0].id == p2.id


async def test_list_active_empty(db_session: AsyncSession) -> None:
    active = await list_active_projects(db_session)
    assert active == []


async def test_create_duplicate_spreadsheet_id(db_session: AsyncSession) -> None:
    await create_project(db_session, address="ул. Ленина, 1", spreadsheet_id="sheet-123")

    with pytest.raises(IntegrityError):
        await create_project(db_session, address="ул. Мира, 5", spreadsheet_id="sheet-123")


async def test_archive_not_found(db_session: AsyncSession) -> None:
    with pytest.raises(NoResultFound):
        await archive_project(db_session, ProjectId(uuid.uuid4()))
