"""Model-call records for the AI Activity screen (BL-006). Behind the access gate. Cost figures are estimates."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import SessionDep
from app.schemas.activity import ActivityBatch, ActivityPage, ActivityStored
from app.services import activity

router = APIRouter(prefix="/activity", tags=["activity"])


@router.post("", response_model=ActivityStored, status_code=status.HTTP_201_CREATED)
async def post_activity(body: ActivityBatch, session: SessionDep) -> ActivityStored:
    """The model calls of one chat turn (agents only). A call id sent twice is stored once."""
    return ActivityStored(stored=await activity.store(session, body))


@router.get("", response_model=ActivityPage)
async def get_activity(
    session: SessionDep,
    session_id: Annotated[str, Query(min_length=1, max_length=200)],
    cursor: Annotated[str | None, Query(max_length=20)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> ActivityPage:
    """A session's model calls, oldest first, with totals over all of them (cost, time, saving vs the strong model)."""
    return await activity.list_for_session(session, session_id, cursor, limit)
