"""Backend settings. Every value comes from the environment; see .env.example for local values."""

from __future__ import annotations

from typing import Literal

from ag_common.settings import DbSettings, GcpSettings
from pydantic_settings import SettingsConfigDict


class Settings(DbSettings, GcpSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Events: "pubsub" in the cloud, "http" locally (posts the push envelope to the function), "noop" in tests
    events_mode: Literal["pubsub", "http", "noop"] = "http"
    events_topic: str = "ag-knowledge-events"
    events_http_url: str = "http://localhost:8082/"

    # Jobs: "cloudrun" calls the Cloud Run Admin API; "local" explains how to run the job container
    jobs_mode: Literal["cloudrun", "local"] = "local"
    reindex_job_name: str = "ag-reindex-knowledge"
    region: str = "us-central1"

    # Shared-password access gate (app/core/auth.py). In the cloud APP_PASSWORD comes from Secret Manager, which CI
    # fills from the Mars CI/CD variable APP_PASSWORD. Empty = every protected route answers 503 (fail closed).
    app_password: str = ""
    auth_ttl_hours: int = 168  # 7 days
    auth_cookie_secure: bool = True  # false only for plain http://localhost

    # Uploaded supplier documents (BL-003): a private GCS bucket in the cloud; when empty, a local directory (compose
    # mounts a volume at /data/documents).
    documents_bucket: str = ""
    documents_dir: str = "/data/documents"

    # Measured with gemini-embedding-001 on the seed set: on-topic 0.64-0.75, off-topic 0.49-0.54.
    search_min_score: float = 0.6
