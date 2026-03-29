"""Project orchestration service: DB + Google Sheets + Google Drive."""

from loguru import logger

from foreman_expense_bot.models.project import Project
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.services.sheets.client import SheetsClient
from foreman_expense_bot.services.sheets.project_spreadsheet import create_project_spreadsheet
from foreman_expense_bot.services.storage.drive import DriveClient


class ProjectService:
    """Orchestrates project creation across DB, Sheets, and Drive."""

    def __init__(
        self, project_repo: ProjectRepo, sheets_client: SheetsClient, drive_client: DriveClient
    ) -> None:
        self._project_repo = project_repo
        self._sheets_client = sheets_client
        self._drive_client = drive_client

    async def create_project(
        self, *, address: str, client_name: str | None = None, client_email: str | None = None
    ) -> Project:
        """Create a project: Google Sheets + Drive folder + DB record.

        Google resources are created first so that if they fail,
        no orphan DB record is left behind.
        """
        log = logger.bind(address=address)
        log.info("Creating project")

        # 1. Create Google Sheets spreadsheet
        spreadsheet = await create_project_spreadsheet(self._sheets_client, title=address)
        log.info("Spreadsheet created", spreadsheet_id=spreadsheet.spreadsheet_id)

        # 2. Create Drive folder for receipts
        folder = await self._drive_client.create_folder(f"Чеки: {address}")
        log.info("Drive folder created", folder_id=folder["id"])

        # 3. Share spreadsheet with client (view-only) if email provided
        if client_email:
            await self._drive_client.share_file(spreadsheet.spreadsheet_id, client_email, "reader")
            log.info("Spreadsheet shared", email=client_email)

        # 4. Persist to DB (commit happens via dishka session scope)
        project = await self._project_repo.create(
            address=address,
            client_name=client_name,
            client_email=client_email,
            spreadsheet_id=spreadsheet.spreadsheet_id,
            spreadsheet_url=spreadsheet.spreadsheet_url,
            drive_folder_id=folder["id"],
        )
        log.info("Project saved to DB", project_id=str(project.id))

        return project
