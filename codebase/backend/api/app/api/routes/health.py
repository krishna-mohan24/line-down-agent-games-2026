from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.deps import SessionDep
from app.schemas.other import Health

router = APIRouter(tags=["health"])


@router.get("/health", response_model=Health)
async def health(session: SessionDep) -> JSONResponse:
    database = vector = "ok"
    try:
        await session.execute(text("SELECT 1"))
        if not await session.scalar(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")):
            vector = "error: extension 'vector' not installed (run migrations)"
    except Exception as exc:  # report, don't crash: this endpoint exists to explain what is wrong
        database = vector = f"error: {type(exc).__name__}"
    ok = database == "ok" and vector == "ok"
    body = Health(status="ok" if ok else "degraded", database=database, vector=vector)
    return JSONResponse(body.model_dump(), status_code=200 if ok else 503)
