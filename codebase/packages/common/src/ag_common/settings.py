"""Settings shared by every service that talks to the `app` database or to Vertex AI.

Values come from environment variables (and a local `.env` file when present). Nothing secret has a default:
`DB_PASSWORD` comes from `.env` locally and from Secret Manager in the cloud.
"""

from __future__ import annotations

from urllib.parse import quote

from pydantic_settings import BaseSettings, SettingsConfigDict


class DbSettings(BaseSettings):
    """Postgres connection. `DATABASE_URL` overrides the individual parts (useful for tests)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "app"
    db_user: str = "app"
    db_password: str = ""
    database_url: str | None = None

    @property
    def async_url(self) -> str:
        if self.database_url:
            return self.database_url
        user = quote(self.db_user, safe="")
        password = quote(self.db_password, safe="")
        return f"postgresql+asyncpg://{user}:{password}@{self.db_host}:{self.db_port}/{self.db_name}"


class GcpSettings(BaseSettings):
    """Vertex AI access. Authentication is Application Default Credentials: never an API key."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    google_cloud_project: str = ""
    embedding_model: str = "gemini-embedding-001"
    # Embedding models are regional: gemini-embedding-001 is not served from the "global" endpoint (404).
    embedding_location: str = "us-central1"
    # true = deterministic fake vectors, no Vertex AI calls (tests, offline demos)
    embeddings_fake: bool = False
