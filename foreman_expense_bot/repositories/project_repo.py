from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.exc import NoResultFound
from sqlalchemy.ext.asyncio import AsyncSession

from foreman_expense_bot.models.project import Project, ProjectStatus

if TYPE_CHECKING:
    from collections.abc import Sequence

    from foreman_expense_bot.types import ProjectId


class ProjectRepo:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        address: str,
        client_name: str | None = None,
        client_email: str | None = None,
        spreadsheet_id: str | None = None,
        spreadsheet_url: str | None = None,
        drive_folder_id: str | None = None,
        receipts_folder_id: str | None = None,
    ) -> Project:
        project = Project(
            address=address,
            client_name=client_name,
            client_email=client_email,
            spreadsheet_id=spreadsheet_id,
            spreadsheet_url=spreadsheet_url,
            drive_folder_id=drive_folder_id,
            receipts_folder_id=receipts_folder_id,
        )
        self._session.add(project)
        await self._session.flush()
        return project

    async def get_by_id(self, project_id: ProjectId) -> Project | None:
        return await self._session.get(Project, project_id)

    async def list_active(self) -> Sequence[Project]:
        return await self.get_by_status(ProjectStatus.active)

    async def archive(self, project_id: ProjectId) -> Project:
        project = await self._session.get(Project, project_id)
        if project is None:
            msg = f"Project {project_id} not found"
            raise NoResultFound(msg)
        project.status = ProjectStatus.archived
        await self._session.flush()
        return project

    async def get_by_status(self, status: ProjectStatus) -> Sequence[Project]:
        stmt = select(Project).where(Project.status == status).order_by(Project.created_at)
        return (await self._session.scalars(stmt)).all()
