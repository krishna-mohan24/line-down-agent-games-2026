"""Test setup. API tests need Postgres with pgvector (docker compose's `postgres` service or CI's service container).

TEST_DATABASE_URL defaults to the local compose database `app_test`, created by codebase/docker/postgres/init.sh.
Embeddings are faked (deterministic), events go nowhere, so tests never call Google Cloud.
"""

from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path

import pytest

TEST_PASSWORD = "test-password-123"
TEST_DB_URL = os.getenv("TEST_DATABASE_URL", "postgresql+asyncpg://app:changeme-local@localhost:5432/app_test")

os.environ.update(
    DATABASE_URL=TEST_DB_URL,
    EMBEDDINGS_FAKE="true",
    EVENTS_MODE="noop",
    JOBS_MODE="local",
    LOG_FORMAT="text",
    APP_PASSWORD=TEST_PASSWORD,
    AUTH_COOKIE_SECURE="false",  # TestClient talks plain http; a Secure cookie would not be sent back
    DOCUMENTS_BUCKET="",  # uploads go to a throwaway local directory, never GCS
    DOCUMENTS_DIR=tempfile.mkdtemp(prefix="ag-documents-"),
)


def _db_available() -> bool:
    import asyncpg

    async def probe() -> bool:
        try:
            conn = await asyncpg.connect(TEST_DB_URL.replace("postgresql+asyncpg", "postgresql"), timeout=3)
        except Exception:
            return False
        await conn.close()
        return True

    return asyncio.run(probe())


@pytest.fixture(scope="session")
def migrated_db() -> str:
    if not _db_available():
        pytest.skip(f"Postgres not reachable at TEST_DATABASE_URL ({TEST_DB_URL.split('@')[-1]})")
    from alembic import command
    from alembic.config import Config

    config = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    return TEST_DB_URL


@pytest.fixture()
def client(migrated_db):
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    with TestClient(create_app(Settings())) as c:
        assert c.post("/api/auth/login", json={"password": TEST_PASSWORD}).status_code == 204
        yield c


@pytest.fixture()
def anon_client():
    """No sign-in and no database needed: for the access-gate tests."""
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    with TestClient(create_app(Settings())) as c:
        yield c
