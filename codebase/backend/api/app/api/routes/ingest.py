"""Domain data in (ADR 018). Behind the access gate like every route (not in PUBLIC_PATHS).

The assistant never calls these (product C8: it changes no ERP data); only the operator's loader does.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.api.deps import SessionDep
from app.schemas.ingest import ErpIngest, GraphIngest, IngestCounts, TermsIngest
from app.services import ingest

router = APIRouter(prefix="/ingest", tags=["ingest"])


@router.post("/graph", response_model=IngestCounts)
async def ingest_graph(body: GraphIngest, session: SessionDep) -> IngestCounts:
    """Upsert nodes and edges (source `erp` or `seed`). Never deletes, never overwrites a document link."""
    try:
        counts = await ingest.ingest_graph(session, body)
    except ingest.UnknownReference as exc:
        raise HTTPException(422, str(exc)) from exc
    await session.commit()
    return IngestCounts(counts=counts)


@router.post("/erp", response_model=IngestCounts)
async def ingest_erp(body: ErpIngest, session: SessionDep) -> IngestCounts:
    """Upsert production plans and inventory; replace the open shipments of each part named in the payload."""
    try:
        counts = await ingest.ingest_erp(session, body)
    except ingest.UnknownReference as exc:
        raise HTTPException(422, str(exc)) from exc
    await session.commit()
    return IngestCounts(counts=counts)


@router.post("/terms", response_model=IngestCounts)
async def ingest_terms(body: TermsIngest, session: SessionDep) -> IngestCounts:
    """Upsert one set of purchase terms and link the listed suppliers to it. Load the graph first (the suppliers must
    exist). Never deletes; calls no embedding service (clauses are embedded on the first semantic lookup)."""
    try:
        counts = await ingest.ingest_terms(session, body)
    except ingest.UnknownReference as exc:
        raise HTTPException(422, str(exc)) from exc
    await session.commit()
    return IngestCounts(counts=counts)
