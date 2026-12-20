"""GET /agents/health — liveness plus a sessions-database check."""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.api.deps import ServicesDep
from app.core.logging import log_event

router = APIRouter()


@router.get("/health")
async def health(services: ServicesDep) -> JSONResponse:
    try:
        await asyncio.wait_for(
            services.session_service.list_sessions(app_name="__health__", user_id="__health__"), timeout=3.0
        )
        return JSONResponse({"status": "ok", "sessions": "ok"})
    except Exception as exc:  # report, don't crash
        # This endpoint is public: return only the error type; the details (hosts, users) go to the logs.
        log_event("health_degraded", level=logging.WARNING, error=type(exc).__name__, detail=str(exc)[:300])
        return JSONResponse(status_code=503, content={"status": "degraded", "sessions": f"error: {type(exc).__name__}"})
