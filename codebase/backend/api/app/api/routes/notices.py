"""Draft notices to suppliers (BL-004). Behind the access gate. There is no send route, by design (C1)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, status
from fastapi.responses import JSONResponse

from app.api.deps import SessionDep
from app.schemas.contracts import Notice, NoticeCreate, NoticeList
from app.services import notices

router = APIRouter(prefix="/notices", tags=["notices"])


@router.post(
    "",
    response_model=Notice,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": Notice, "description": "Same idempotency key: the existing draft"}},
)
async def create_notice(body: NoticeCreate, session: SessionDep) -> JSONResponse:
    """Create one draft notice (agents only). The supplier must be on a confirmed path from the site to a vehicle."""
    notice, created = await notices.create(session, body)
    return JSONResponse(notice.model_dump(mode="json"), status_code=201 if created else 200)


@router.get("", response_model=NoticeList)
async def list_notices(
    session: SessionDep, session_id: Annotated[str, Query(min_length=1, max_length=200)]
) -> NoticeList:
    return NoticeList(items=await notices.list_for_session(session, session_id))


@router.post("/{notice_id}/approve", response_model=Notice)
async def approve_notice(notice_id: str, session: SessionDep) -> Notice:
    """A person's approval of a draft. It marks the notice approved; nothing is sent."""
    return await notices.approve(session, notice_id)
