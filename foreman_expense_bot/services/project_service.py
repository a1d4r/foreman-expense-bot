"""Project orchestration service: DB + Google Sheets + Google Drive."""

import logfire

from loguru import logger

from foreman_expense_bot.config import Settings
from foreman_expense_bot.models.project import Project
from foreman_expense_bot.repositories.project_repo import ProjectRepo
from foreman_expense_bot.services.sheets.client import SheetsClient
from foreman_expense_bot.services.sheets.project_spreadsheet import create_project_spreadsheet
from foreman_expense_bot.services.storage.drive import DriveClient


class ProjectService:
    """Orchestrates project creation across DB, Sheets, and Drive."""

    def __init__(
        self,
        project_repo: ProjectRepo,
        sheets_client: SheetsClient,
        drive_client: DriveClient,
        settings: Settings,
    ) -> None:
        self._project_repo = project_repo
        self._sheets_client = sheets_client
        self._drive_client = drive_client
        self._root_folder_id = settings.google_drive_root_folder_id

    async def create_project(
        self, *, address: str, client_name: str | None = None, client_email: str | None = None
    ) -> Project:
        """Create a project: Drive folder + Google Sheets + DB record.

        Steps:
        1. Create project folder under root folder
        2. Create Google Sheets spreadsheet
        3. Move spreadsheet into project folder
        4. Create "Чеки" folder inside project folder
        5. Share folder (no notification) + spreadsheet (with notification) if client_email
        6. Save to DB

        On partial failure, created Google resources are logged for manual cleanup.
        """
        log = logger.bind(address=address)
        log.info("Creating project")

        created_resources: dict[str, str] = {}

        with logfire.span("Creating project", address=address):
            try:
                # 1. Create project folder
                project_folder = await self._drive_client.create_folder(
                    address, self._root_folder_id
                )
                project_folder_id = project_folder["id"]
                created_resources["project_folder_id"] = project_folder_id
                log.info("Project folder created", folder_id=project_folder_id)

                # 2. Create Google Sheets spreadsheet
                spreadsheet = await create_project_spreadsheet(
                    self._sheets_client, title=f"Расходы - {address}"
                )
                created_resources["spreadsheet_id"] = spreadsheet.spreadsheet_id
                log.info("Spreadsheet created", spreadsheet_id=spreadsheet.spreadsheet_id)

                # 3. Move spreadsheet into project folder
                await self._drive_client.move_file(spreadsheet.spreadsheet_id, project_folder_id)
                log.info("Spreadsheet moved to project folder")

                # 4. Create "Чеки" folder
                receipts_folder = await self._drive_client.create_folder("Чеки", project_folder_id)
                receipts_folder_id = receipts_folder["id"]
                created_resources["receipts_folder_id"] = receipts_folder_id
                log.info("Receipts folder created", folder_id=receipts_folder_id)

                # 5. Share with client if email provided
                if client_email:
                    await self._drive_client.share_file(
                        project_folder_id, client_email, "reader", send_notification=False
                    )
                    await self._drive_client.share_file(
                        spreadsheet.spreadsheet_id, client_email, "reader", send_notification=True
                    )
                    log.info("Shared with client", email=client_email)
            except Exception:
                if created_resources:
                    log.exception(
                        "Project creation failed; orphaned Google resources may need manual cleanup",
                        **created_resources,
                    )
                raise

            # 6. Persist to DB
            project = await self._project_repo.create(
                address=address,
                client_name=client_name,
                client_email=client_email,
                spreadsheet_id=spreadsheet.spreadsheet_id,
                spreadsheet_url=spreadsheet.spreadsheet_url,
                drive_folder_id=project_folder_id,
                receipts_folder_id=receipts_folder_id,
            )
            log.info("Project saved to DB", project_id=str(project.id))

        return project
