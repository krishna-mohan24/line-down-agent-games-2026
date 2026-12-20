"""ERP business API (BL-002). Behind the access gate like every route."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.schemas.erp import RunwayResponse
from app.services import runway as runway_service

router = APIRouter(prefix="/erp", tags=["erp"])


@router.get("/runway", response_model=RunwayResponse)
async def runway(
    session: SessionDep,
    vehicle: Annotated[str, Query(min_length=1, max_length=200)],
    site: Annotated[str, Query(min_length=1, max_length=200)],
    line: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
) -> RunwayResponse:
    """Production runway per affected part and for the line (BR5), and weekly revenue at risk counted once (BR6)."""
    return await runway_service.runway(session, vehicle, site, line)
