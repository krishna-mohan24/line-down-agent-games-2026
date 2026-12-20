"""The normalized SSE protocol of `POST /agents/chat/stream` (see codebase/docs/api-contracts.md).

One Pydantic model per event type. `to_sse(event)` renders an event in the wire format

    event: <type>
    data: <json>
    <blank line>

and `PING` is the keep-alive comment sent every 15 s. The frontend depends on these shapes only, never on ADK's raw
events, so ADK can be upgraded without touching the UI.
"""

from __future__ import annotations

import json
from typing import Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

PING = ": ping\n\n"

StepKind = Literal["tool", "agent"]
StepStatus = Literal["running", "done", "error"]
CardKind = Literal["exposure", "runway", "link_proposals", "obligations", "notice_draft"]


class _Event(BaseModel):
    """Base class. `event_type` is the SSE `event:` name; it is not part of the JSON data."""

    model_config = ConfigDict(extra="forbid")
    event_type: ClassVar[str] = ""


class Step(BaseModel):
    id: str
    kind: StepKind
    name: str
    label: str
    status: StepStatus
    args: dict[str, Any] | None = None
    summary: str | None = None
    started_at: int  # epoch milliseconds
    ended_at: int | None = None


class Source(BaseModel):
    n: int
    title: str
    url: str | None = None
    snippet: str = ""
    slug: str | None = None


class Card(BaseModel):
    """A tool result shown verbatim by the UI's renderer for `kind` (ADR 009). Never model text.

    `id` is the id of the tool step that produced it; the stream adapter fills it in, so extractors leave it empty.
    """

    id: str = ""
    kind: CardKind
    data: dict[str, Any]


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    llm_calls: int = 0

    @classmethod
    def from_metadata(cls, usage_metadata: Any) -> Usage:
        """One model call's usage from a google-genai `usage_metadata` (None-safe). Thought tokens count as output."""
        um = usage_metadata
        return cls(
            input_tokens=getattr(um, "prompt_token_count", None) or 0,
            output_tokens=(getattr(um, "candidates_token_count", None) or 0)
            + (getattr(um, "thoughts_token_count", None) or 0),
            llm_calls=1,
        )

    def add(self, other: Usage) -> Usage:
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            llm_calls=self.llm_calls + other.llm_calls,
        )


class SessionEvent(_Event):
    event_type: ClassVar[str] = "session"
    session_id: str
    title: str


class ThoughtEvent(_Event):
    event_type: ClassVar[str] = "thought"
    id: str
    stage: str
    text: str


class StepEvent(_Event):
    """Wraps a Step; serialized flat (the data *is* the Step)."""

    event_type: ClassVar[str] = "step"
    step: Step

    def data(self) -> dict[str, Any]:
        return self.step.model_dump(mode="json")


class TextEvent(_Event):
    event_type: ClassVar[str] = "text"
    delta: str


class CardEvent(_Event):
    """Sent right after the `step` (status `done`) of the tool whose result it carries."""

    event_type: ClassVar[str] = "card"
    id: str
    kind: CardKind
    data: dict[str, Any]

    @classmethod
    def from_card(cls, card: Card) -> CardEvent:
        return cls(id=card.id, kind=card.kind, data=card.data)


class SourcesEvent(_Event):
    event_type: ClassVar[str] = "sources"
    items: list[Source] = Field(default_factory=list)


class SuggestionEvent(_Event):
    event_type: ClassVar[str] = "suggestion"
    next_prompt: str


class DoneEvent(_Event):
    event_type: ClassVar[str] = "done"
    message_id: str
    usage: Usage
    latency_ms: int
    model: str


class ErrorEvent(_Event):
    event_type: ClassVar[str] = "error"
    code: str
    message: str
    retryable: bool = False


ProtocolEvent = (
    SessionEvent
    | ThoughtEvent
    | StepEvent
    | TextEvent
    | CardEvent
    | SourcesEvent
    | SuggestionEvent
    | DoneEvent
    | ErrorEvent
)


def event_data(event: _Event) -> dict[str, Any]:
    if isinstance(event, StepEvent):
        return event.data()
    return event.model_dump(mode="json")


def to_sse(event: _Event) -> str:
    """Render one protocol event as an SSE frame. JSON is compact and keeps non-ASCII characters."""
    data = json.dumps(event_data(event), ensure_ascii=False, separators=(",", ":"))
    # JSON never contains raw newlines (they are escaped), so a single `data:` line is always valid.
    return f"event: {event.event_type}\ndata: {data}\n\n"
