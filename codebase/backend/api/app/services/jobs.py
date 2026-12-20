"""Start the reindex Cloud Run job (in the cloud) or explain how to run it (locally)."""

from __future__ import annotations

import logging
import uuid

import httpx
from ag_common.jobs import run_job

from app.core.config import Settings
from app.core.errors import ApiError
from app.schemas.other import ReindexResponse

log = logging.getLogger(__name__)


async def start_reindex(settings: Settings, article_ids: list[uuid.UUID] | None) -> ReindexResponse:
    if settings.jobs_mode == "local":
        return ReindexResponse(
            mode="local",
            message="Local mode: run the job container with `docker compose run --rm reindex` (from codebase/).",
        )
    env = {"ARTICLE_IDS": ",".join(str(i) for i in article_ids)} if article_ids else None
    try:
        execution = await run_job(settings.google_cloud_project, settings.region, settings.reindex_job_name, env)
    except httpx.HTTPError as exc:
        log.exception("could not start the reindex job")
        raise ApiError(503, f"Could not start the reindex job ({type(exc).__name__})", retryable=True) from exc
    log.info("reindex job started", extra={"execution": execution})
    return ReindexResponse(mode="cloudrun", execution=execution, message="Reindex started")
