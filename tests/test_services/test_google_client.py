"""Tests for Google client: ServiceAccountCreds creation from file."""

import json

from pathlib import Path

import pytest

from foreman_expense_bot.services.google_client import GOOGLE_SCOPES, create_service_account_creds

TEST_SA_FILE = Path("credentials/service_account_test.json")


class TestCreateServiceAccountCreds:
    def test_creates_creds_from_file(self) -> None:
        creds = create_service_account_creds(TEST_SA_FILE)

        assert creds.scopes == GOOGLE_SCOPES
        assert creds["project_id"] == "test-project-123"
        assert creds["client_email"] == "test@test-project-123.iam.gserviceaccount.com"
        assert creds["type"] == "service_account"

    def test_scopes_include_spreadsheets_and_drive(self) -> None:
        assert "https://www.googleapis.com/auth/spreadsheets" in GOOGLE_SCOPES
        assert "https://www.googleapis.com/auth/drive" in GOOGLE_SCOPES

    def test_file_not_found_raises_error(self, tmp_path: Path) -> None:
        missing = tmp_path / "does_not_exist.json"
        with pytest.raises(FileNotFoundError):
            create_service_account_creds(missing)

    def test_invalid_json_raises_error(self, tmp_path: Path) -> None:
        bad_file = tmp_path / "bad.json"
        bad_file.write_text("not-a-json")
        with pytest.raises(json.JSONDecodeError):
            create_service_account_creds(bad_file)

    def test_private_key_preserved(self) -> None:
        creds = create_service_account_creds(TEST_SA_FILE)

        expected = json.loads(TEST_SA_FILE.read_text(encoding="utf-8"))
        assert creds["private_key"] == expected["private_key"]
