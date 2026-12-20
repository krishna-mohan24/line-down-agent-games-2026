"""Test setup: no network, no Google Cloud. Env is set before the app modules read settings."""

import os

os.environ.setdefault("GOOGLE_CLOUD_PROJECT", "test-project")
os.environ.setdefault("GOOGLE_CLOUD_LOCATION", "global")
os.environ.setdefault("BACKEND_BASE_URL", "http://backend.test")
os.environ.setdefault("SESSION_DB_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("LOG_FORMAT", "text")

TEST_PASSWORD = "test-password-123"
os.environ["APP_PASSWORD"] = TEST_PASSWORD  # assigned, not setdefault: a CI variable of the same name must not leak in
