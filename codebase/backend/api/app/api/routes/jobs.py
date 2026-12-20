from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import SettingsDep
from app.schemas.other import ReindexRequest, ReindexResponse
from app.services.jobs import start_reindex

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("/reindex", response_model=ReindexResponse, status_code=status.HTTP_202_ACCEPTED)
async def reindex(body: ReindexRequest, settings: SettingsDep) -> ReindexResponse:
    """Start the reindex Cloud Run job (embeds missing or stale chunks). Optional: limit it to some articles."""
    return await start_reindex(settings, body.article_ids)
