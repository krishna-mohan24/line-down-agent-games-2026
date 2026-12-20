"""GET/DELETE /agents/sessions… — chat history for the sidebar, rebuilt from ADK session state."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response
from fastapi.responses import JSONResponse

from app.api.deps import ServicesDep, error_response
from app.registry import get_spec
from app.services.turns import iso_from_epoch, messages_from_state

router = APIRouter()

UserId = Annotated[str, Query(min_length=1, max_length=128)]
AgentId = Annotated[str, Query(min_length=1, max_length=64)]


@router.get("/sessions")
async def list_sessions(services: ServicesDep, user_id: UserId, agent_id: AgentId = "blast_radius") -> JSONResponse:
    if get_spec(agent_id) is None:
        return error_response(404, "unknown_agent", f"Unknown agent {agent_id!r}")
    response = await services.session_service.list_sessions(app_name=agent_id, user_id=user_id)
    sessions = sorted(response.sessions, key=lambda s: s.last_update_time or 0, reverse=True)
    items = []
    for s in sessions:
        title = (s.state or {}).get("title")
        if not title:  # some session services don't return state when listing
            full = await services.session_service.get_session(app_name=agent_id, user_id=user_id, session_id=s.id)
            title = (full.state or {}).get("title") if full else None
        updated_at = iso_from_epoch(s.last_update_time)
        items.append({"id": s.id, "agent_id": agent_id, "title": title or "New chat", "updated_at": updated_at})
    return JSONResponse({"items": items})


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: str, services: ServicesDep, user_id: UserId, agent_id: AgentId = "blast_radius"
) -> JSONResponse:
    if get_spec(agent_id) is None:
        return error_response(404, "unknown_agent", f"Unknown agent {agent_id!r}")
    session = await services.session_service.get_session(app_name=agent_id, user_id=user_id, session_id=session_id)
    if session is None:
        return error_response(404, "not_found", "Session not found")
    state = session.state or {}
    return JSONResponse(
        {
            "id": session.id,
            "agent_id": agent_id,
            "title": state.get("title") or "New chat",
            "messages": messages_from_state(state),
        }
    )


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(
    session_id: str, services: ServicesDep, user_id: UserId, agent_id: AgentId = "blast_radius"
) -> Response:
    if get_spec(agent_id) is not None:
        session = await services.session_service.get_session(app_name=agent_id, user_id=user_id, session_id=session_id)
        if session is not None:
            await services.session_service.delete_session(app_name=agent_id, user_id=user_id, session_id=session_id)
    return Response(status_code=204)
