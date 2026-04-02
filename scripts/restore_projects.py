"""Restore project records in DB from Google Drive folder structure.

Reads the root Drive folder, finds project subfolders, spreadsheets, and receipt folders,
then inserts corresponding rows into the projects table.

Usage:
    uv run python scripts/restore_projects.py
"""

import asyncio

from aiogoogle import Aiogoogle
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_engine_from_config, create_async_engine

from foreman_expense_bot.config import get_settings
from foreman_expense_bot.services.google_client import create_client_creds, create_user_creds


async def list_children(aiogoogle: Aiogoogle, drive: object, folder_id: str, mime_filter: str) -> list[dict]:
    """List children of a folder filtered by MIME type."""
    q = f"'{folder_id}' in parents and mimeType='{mime_filter}' and trashed=false"
    resp = await aiogoogle.as_user(
        drive.files.list(q=q, fields="files(id, name)"),
    )
    return resp.get("files", [])


async def main() -> None:
    settings = get_settings()
    user_creds = create_user_creds(settings)
    client_creds = create_client_creds(settings)
    root_folder_id = settings.google_drive_root_folder_id

    engine = create_async_engine(settings.database_url)

    async with Aiogoogle(user_creds=user_creds, client_creds=client_creds) as aiogoogle:
        drive = await aiogoogle.discover("drive", "v3")

        # List project folders in root
        project_folders = await list_children(
            aiogoogle, drive, root_folder_id, "application/vnd.google-apps.folder",
        )

        print(f"Found {len(project_folders)} project folder(s) in Drive root\n")

        projects = []
        for folder in project_folders:
            folder_id = folder["id"]
            folder_name = folder["name"]
            print(f"  Folder: {folder_name} ({folder_id})")

            # Find spreadsheet inside project folder
            spreadsheets = await list_children(
                aiogoogle, drive, folder_id, "application/vnd.google-apps.spreadsheet",
            )
            # Find "Чеки" subfolder
            subfolders = await list_children(
                aiogoogle, drive, folder_id, "application/vnd.google-apps.folder",
            )
            receipts_folder = next((f for f in subfolders if f["name"] == "Чеки"), None)

            if not spreadsheets:
                print(f"    SKIP: no spreadsheet found")
                continue
            if not receipts_folder:
                print(f"    SKIP: no 'Чеки' folder found")
                continue

            sheet = spreadsheets[0]
            spreadsheet_id = sheet["id"]
            spreadsheet_url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}"
            receipts_folder_id = receipts_folder["id"]

            print(f"    Spreadsheet: {sheet['name']} ({spreadsheet_id})")
            print(f"    Receipts folder: {receipts_folder_id}")

            projects.append({
                "address": folder_name,
                "spreadsheet_id": spreadsheet_id,
                "spreadsheet_url": spreadsheet_url,
                "drive_folder_id": folder_id,
                "receipts_folder_id": receipts_folder_id,
            })

    if not projects:
        print("\nNo projects to restore.")
        return

    print(f"\n--- Inserting {len(projects)} project(s) into DB ---\n")

    async with engine.begin() as conn:
        for p in projects:
            await conn.execute(
                text(
                    "INSERT INTO projects (id, address, spreadsheet_id, spreadsheet_url, "
                    "drive_folder_id, receipts_folder_id) "
                    "VALUES (gen_random_uuid(), :address, :spreadsheet_id, :spreadsheet_url, "
                    ":drive_folder_id, :receipts_folder_id) "
                    "ON CONFLICT (spreadsheet_id) DO NOTHING"
                ),
                p,
            )
            print(f"  Inserted: {p['address']}")

    await engine.dispose()
    print("\nDone!")


if __name__ == "__main__":
    asyncio.run(main())