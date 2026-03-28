import json

from pathlib import Path

from aiogoogle.auth.creds import ServiceAccountCreds

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def create_service_account_creds(service_account_file: Path) -> ServiceAccountCreds:
    service_account_key = json.loads(service_account_file.read_text(encoding="utf-8"))
    return ServiceAccountCreds(scopes=GOOGLE_SCOPES, **service_account_key)
