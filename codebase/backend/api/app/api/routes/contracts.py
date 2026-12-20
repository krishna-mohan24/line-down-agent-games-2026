"""Standard purchase terms (BL-004). Read only, behind the access gate like every route."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import EmbedderDep, SessionDep
from app.schemas.contracts import ClauseLookup
from app.services import contracts

router = APIRouter(prefix="/contracts", tags=["contracts"])


@router.get("/clauses", response_model=ClauseLookup)
async def clauses(
    session: SessionDep,
    embedder: EmbedderDep,
    topics: Annotated[list[str] | None, Query()] = None,
    q: Annotated[str | None, Query(min_length=1, max_length=500)] = None,
    supplier_id: uuid.UUID | None = None,
    top_k: Annotated[int, Query(ge=1, le=10)] = contracts.DEFAULT_TOP_K,
    min_score: Annotated[float, Query(ge=0, le=1)] = contracts.DEFAULT_MIN_SCORE,
) -> ClauseLookup:
    """Clauses by topic tag first, else by semantic match on `q`. An empty list means no clause covers it."""
    return await contracts.lookup(session, embedder, topics or [], q, supplier_id, top_k, min_score)
