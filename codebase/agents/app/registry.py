"""Agent registry. To add an agent: create `app/agents/<name>/` (copy blast_radius), add one line to `_register_all()`.

An `AgentSpec` is everything the generic chat endpoint needs to run an agent and stream it with the shared protocol:
how to build the root ADK agent/workflow, its catalog card, the stages for the thought narrator, which author's text
is the user-facing answer, and how to turn tool results into numbered sources and into cards (ADR 009).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from app.core.config import Settings
from app.streaming.adk_adapter import (
    CardExtractor,
    SourceExtractor,
    StepSummarizer,
    default_summary,
    no_cards,
    no_sources,
)
from app.streaming.stages import Stage


class StarterPrompt(BaseModel):
    title: str
    prompt: str


class ToolInfo(BaseModel):
    name: str
    label: str
    description: str


class AgentCard(BaseModel):
    id: str
    name: str
    description: str
    icon: str  # Lucide name (lucide.dev/icons, e.g. "shopping_cart") or a common Material Symbols name
    model: str
    starter_prompts: list[StarterPrompt] = Field(default_factory=list)
    tools: list[ToolInfo] = Field(default_factory=list)


@dataclass(frozen=True)
class AgentSpec:
    id: str
    card: Callable[[Settings], AgentCard]
    build_root_agent: Callable[[Settings], Any]  # returns an ADK BaseAgent or a Workflow (BaseNode)
    stages: Sequence[Stage]
    answer_author: str
    source_extractor: SourceExtractor = no_sources
    card_extractor: CardExtractor = no_cards
    step_summarizer: StepSummarizer = default_summary
    agent_labels: dict[str, str] = field(default_factory=dict)

    def tool_labels(self, settings: Settings) -> dict[str, str]:
        return {t.name: t.label for t in self.card(settings).tools}


_REGISTRY: dict[str, AgentSpec] = {}


def register(spec: AgentSpec) -> None:
    if spec.id in _REGISTRY:
        raise ValueError(f"Agent {spec.id!r} is already registered")
    _REGISTRY[spec.id] = spec


def _register_all() -> None:
    from app.agents.blast_radius import SPEC as BLAST_RADIUS

    register(BLAST_RADIUS)
    # register(MY_AGENT)  ← add your agent here


def get_registry() -> dict[str, AgentSpec]:
    if not _REGISTRY:
        _register_all()
    return _REGISTRY


def get_spec(agent_id: str) -> AgentSpec | None:
    return get_registry().get(agent_id)
