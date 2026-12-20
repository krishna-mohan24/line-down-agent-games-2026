"""Fuzzy entity matching on node names (BL-001). Behind the access gate like every route."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.core.errors import ApiError
from app.schemas.graph import NodeKind, ResolveResponse
from app.services import graph

router = APIRouter(prefix="/entities", tags=["entities"])


@router.get("/resolve", response_model=ResolveResponse)
async def resolve(
    session: SessionDep,
    kind: NodeKind,
    q: Annotated[list[str], Query(min_length=1, max_length=10)],
) -> ResolveResponse:
    """Top 5 trigram matches (similarity >= 0.3) per name, best first."""
    if any(not 1 <= len(name) <= 200 for name in q):
        raise ApiError(422, "q: each name must be 1-200 characters", code="invalid_request")
    return ResolveResponse(items=await graph.resolve(session, kind, q))
