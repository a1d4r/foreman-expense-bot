from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.exc import NoResultFound

from foreman_expense_bot.models.project import Project, ProjectStatus

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.ext.asyncio import AsyncSession

    from foreman_expense_bot.types import ProjectId


async def create_project(
    session: AsyncSession,
    *,
    address: str,
    client_name: str | None = None,
    client_email: str | None = None,
    spreadsheet_id: str | None = None,
    spreadsheet_url: str | None = None,
    drive_folder_id: str | None = None,
) -> Project:
    project = Project(
        address=address,
        client_name=client_name,
        client_email=client_email,
        spreadsheet_id=spreadsheet_id,
        spreadsheet_url=spreadsheet_url,
        drive_folder_id=drive_folder_id,
    )
    session.add(project)
    await session.flush()
    return project


async def get_project_by_id(session: AsyncSession, project_id: ProjectId) -> Project | None:
    return await session.get(Project, project_id)


async def list_active_projects(session: AsyncSession) -> Sequence[Project]:
    return await get_projects_by_status(session, ProjectStatus.active)


async def archive_project(session: AsyncSession, project_id: ProjectId) -> Project:
    project = await session.get(Project, project_id)
    if project is None:
        msg = f"Project {project_id} not found"
        raise NoResultFound(msg)
    project.status = ProjectStatus.archived
    await session.flush()
    return project


async def get_projects_by_status(
    session: AsyncSession, status: ProjectStatus
) -> Sequence[Project]:
    stmt = select(Project).where(Project.status == status).order_by(Project.created_at)
    return (await session.scalars(stmt)).all()
