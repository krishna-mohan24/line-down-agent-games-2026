"""A person's approve and reject decisions on proposed links (BL-005). Behind the access gate.

Only the card's buttons call this. The agent has no tool and no client method for it (ADR 007, tested).
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import SessionDep
from app.schemas.proposals import DecisionBatch, DecisionResponse
from app.services import proposals

router = APIRouter(prefix="/proposals", tags=["proposals"])


@router.post("/decisions", response_model=DecisionResponse)
async def decide(body: DecisionBatch, session: SessionDep) -> DecisionResponse:
    """Approve or reject 1 to 50 proposed links in one transaction. Each item reports its own result."""
    return await proposals.decide(session, body)
