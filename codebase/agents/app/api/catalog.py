"""GET /agents/agents — agent cards for the UI (name, description, icon, suggested prompts, tools)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import ServicesDep
from app.registry import get_registry

router = APIRouter()


@router.get("/agents")
async def list_agents(services: ServicesDep) -> dict:
    return {"items": [spec.card(services.settings).model_dump(mode="json") for spec in get_registry().values()]}
