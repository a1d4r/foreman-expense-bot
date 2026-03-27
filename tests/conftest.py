from __future__ import annotations

from dotenv import load_dotenv

load_dotenv(".env.test", override=True)

from pytest_mock_resources import create_postgres_fixture  # noqa: E402

# Required by pytest-alembic: ephemeral PostgreSQL for migration tests
alembic_engine = create_postgres_fixture()
