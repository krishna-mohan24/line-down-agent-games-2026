"""How a workflow declares its stages for the thought narrator, and the signals that move it between them.

A *signal* is a fact the ADK adapter observed in the real event stream (the run started, a tool was called, an agent
produced its first event, the answer started). A *stage* is a named phase of the workflow with a `match` predicate
over signals. The narrator only ever moves forward through the declared stage order.

Example (blast_radius, see app/agents/blast_radius/stages.py):

    STAGES = [
        Stage("understand", "Understand the question", "...", match=on_run_start()),
        Stage("skill", "Load the exposure skill", "...", match=on_tool("load_skill")),
        Stage("trace", "Trace the supplier map", "...", match=on_tool("graph_trace_exposure")),
        Stage("explain", "Explain the verdict", "...", match=on_tool_end("graph_trace_exposure")),
    ]

Multi-agent workflows can also move on agent changes: `on_agent("writer")`, `on_agent_end("researcher")`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

SignalKind = Literal["run_start", "tool_start", "tool_end", "agent_start", "agent_end", "answer_start"]


@dataclass(frozen=True)
class Signal:
    kind: SignalKind
    name: str | None = None  # tool name for tool_*, author for agent_*, answer author for answer_start
    args: Mapping[str, Any] = field(default_factory=dict)


Match = Callable[[Signal], bool]


@dataclass(frozen=True)
class Stage:
    id: str
    label: str
    description: str
    match: Match
    # Fallback lines used when the model-generated plan is unavailable. May contain {question} and {query}.
    templates: tuple[str, ...] = ()


def on_run_start() -> Match:
    return lambda s: s.kind == "run_start"


def on_tool(*names: str) -> Match:
    wanted = set(names)
    return lambda s: s.kind == "tool_start" and s.name in wanted


def on_tool_end(*names: str) -> Match:
    wanted = set(names)
    return lambda s: s.kind == "tool_end" and s.name in wanted


def on_agent(*authors: str) -> Match:
    wanted = set(authors)
    return lambda s: s.kind == "agent_start" and s.name in wanted


def on_agent_end(*authors: str) -> Match:
    wanted = set(authors)
    return lambda s: s.kind == "agent_end" and s.name in wanted


def any_of(*matches: Match) -> Match:
    return lambda s: any(m(s) for m in matches)
