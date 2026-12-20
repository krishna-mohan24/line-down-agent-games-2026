"""Exposure over the confirmed supplier map (BL-001). Behind the access gate like every route."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import PlainTextResponse

from app.api.deps import SessionDep
from app.schemas.graph import ExposureRequest, ExposureResponse, UnknownsPage
from app.services import unknowns

router = APIRouter(prefix="/graph", tags=["graph"])


@router.post("/exposure", response_model=ExposureResponse)
async def exposure(body: ExposureRequest, session: SessionDep) -> ExposureResponse:
    """Rule-based verdict (BR1), each confirmed path with its evidence (BR2), the shortlist of suppliers with no
    upstream records (most urgent first) and their total (BR1c)."""
    return await unknowns.exposure(session, body)


def _request(site: str, vehicle: str | None) -> ExposureRequest:
    return ExposureRequest(site=site, vehicle=vehicle)


@router.get("/unknowns", response_model=UnknownsPage)
async def list_unknowns(
    session: SessionDep,
    site: Annotated[str, Query(min_length=1, max_length=200)],
    vehicle: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=unknowns.MAX_PAGE_SIZE)] = unknowns.PAGE_SIZE,
) -> UnknownsPage:
    """Every supplier with no upstream records, in the same order as the shortlist, one page at a time."""
    return await unknowns.page(session, _request(site, vehicle), offset, limit)


@router.get("/unknowns/export", response_class=PlainTextResponse)
async def export_unknowns(
    session: SessionDep,
    site: Annotated[str, Query(min_length=1, max_length=200)],
    vehicle: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
) -> PlainTextResponse:
    """The full list as CSV (cells that start with = + - @ are defused)."""
    body = await unknowns.to_csv(session, _request(site, vehicle))
    return PlainTextResponse(body, media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="suppliers-without-records.csv"'})
