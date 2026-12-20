from __future__ import annotations

from ag_common.models import Feedback
from fastapi import APIRouter, status

from app.api.deps import SessionDep
from app.schemas.other import Created, FeedbackCreate

router = APIRouter(tags=["feedback"])


@router.post("/feedback", response_model=Created, status_code=status.HTTP_201_CREATED)
async def create_feedback(body: FeedbackCreate, session: SessionDep) -> Created:
    row = Feedback(**body.model_dump())
    session.add(row)
    await session.commit()
    return Created(id=row.id)
