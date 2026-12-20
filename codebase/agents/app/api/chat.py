"""POST /agents/chat/stream — runs a registered agent and streams the normalized SSE protocol.

Order of events: session → (thought | step | card | text)* → sources → suggestion? → done   (or error instead of done).

Guardrails applied here: message length cap (4,000 chars, by validation), RunConfig.max_llm_calls, a timeout on the
agent run, cancellation of the ADK run when the client disconnects (Starlette cancels the response on disconnect),
and failures reported as an `error` event with a `retryable` flag instead of a broken stream.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Annotated, Any

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from google.adk.agents.invocation_context import LlmCallsLimitExceededError
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.events import Event, EventActions
from google.adk.sessions import BaseSessionService
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field, StringConstraints

from app.api.deps import Services, ServicesDep, error_response
from app.clients.backend import get_backend_client
from app.core.genai import thinking_config
from app.core.logging import log_event
from app.registry import AgentSpec, get_spec
from app.services.activity import flush as flush_activity
from app.services.activity import start_turn
from app.services.suggestions import describe_assistant, suggest_next_prompt
from app.services.turns import history_text, make_title, now_iso, with_turn
from app.streaming.adk_adapter import AdkStreamAdapter, AgentRunError
from app.streaming.merge import Heartbeat, merge
from app.streaming.narrator import LlmThoughtGenerator, TemplateThoughtGenerator, ThoughtGenerator, ThoughtNarrator
from app.streaming.protocol import (
    PING,
    DoneEvent,
    ErrorEvent,
    ProtocolEvent,
    SessionEvent,
    SourcesEvent,
    SuggestionEvent,
    TextEvent,
    Usage,
    to_sse,
)

router = APIRouter()

# Said when the model ends a turn with no text and no card (seen once in BL-004 QA): never a blank message.
ACTIVITY_FLUSH_S = 2.0  # the most the answer waits for the backend to store the turn's model calls (BL-006)
EMPTY_ANSWER = "I couldn't put an answer together for that. Please ask again, or rephrase the question."

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


DocumentId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]


class ChatRequest(BaseModel):
    agent_id: str = Field(default="blast_radius", min_length=1, max_length=64)
    session_id: str | None = Field(default=None, max_length=128)
    user_id: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=4000)
    # Documents from POST /api/documents attached to this turn (BL-003 uses them; stored in session state only).
    document_ids: list[DocumentId] = Field(default_factory=list, max_length=5)


@router.post("/chat/stream")
async def chat_stream(body: ChatRequest, services: ServicesDep):
    spec = get_spec(body.agent_id)
    if spec is None:
        return error_response(404, "unknown_agent", f"Unknown agent {body.agent_id!r}")
    if not body.message.strip():
        return error_response(422, "invalid_request", "message must not be blank")
    return StreamingResponse(_stream(body, spec, services), media_type="text/event-stream", headers=SSE_HEADERS)


def _error_event(exc: Exception) -> ErrorEvent:
    """Map a failure to the protocol's `error` event. Messages are generic: internal details go to the logs only."""
    if isinstance(exc, AgentRunError):
        return ErrorEvent(code=exc.code, message=exc.message, retryable=exc.retryable)
    if isinstance(exc, TimeoutError):
        return ErrorEvent(code="timeout", message="The agent took too long to answer.", retryable=True)
    if isinstance(exc, LlmCallsLimitExceededError):
        return ErrorEvent(code="limit_exceeded", message="The agent hit its model-call limit.", retryable=False)
    if isinstance(exc, genai_errors.APIError) and (exc.code == 429 or exc.code >= 500):
        return ErrorEvent(code="model_unavailable", message="The model is busy. Try again shortly.", retryable=True)
    return ErrorEvent(code="internal_error", message="Something went wrong while answering.", retryable=True)


async def _stream(body: ChatRequest, spec: AgentSpec, services: Services) -> AsyncIterator[str]:
    settings = services.settings
    runner = services.runners[spec.id]
    sessions = services.session_service
    started = time.perf_counter()
    message_id = uuid.uuid4().hex
    message = body.message.strip()
    log_ctx = {"agent_id": spec.id, "message_id": message_id}

    try:
        # 1. Session (new or existing). Always the first event.
        if body.session_id:
            session = await sessions.get_session(app_name=spec.id, user_id=body.user_id, session_id=body.session_id)
            if session is None:
                yield to_sse(ErrorEvent(code="session_not_found", message="Session not found", retryable=False))
                return
        else:
            session = await sessions.create_session(
                app_name=spec.id, user_id=body.user_id, state={"title": make_title(message), "turns": {}}
            )
        title = session.state.get("title") or make_title(message)
        yield to_sse(SessionEvent(session_id=session.id, title=title))
        log_ctx["session_id"] = session.id

        # 2. Narrator + adapter, wired by signals. Every model call of the turn is recorded for AI Activity (BL-006);
        # the recorder is set before the tasks that make the calls are created, so they all see it.
        activity_turn = start_turn()
        generator: ThoughtGenerator = (
            LlmThoughtGenerator(services.genai_client, settings.LIGHT_MODEL, thinking_config=thinking_config(settings))
            if services.genai_client is not None
            else TemplateThoughtGenerator()
        )
        narrator = ThoughtNarrator(generator, spec.stages, question=message, timeout_s=settings.THOUGHT_TIMEOUT_S)
        adapter = AdkStreamAdapter(
            answer_author=spec.answer_author,
            source_extractor=spec.source_extractor,
            card_extractor=spec.card_extractor,
            step_summarizer=spec.step_summarizer,
            tool_labels=spec.tool_labels(settings),
            agent_labels=spec.agent_labels,
            on_signal=narrator.signal,
        )

        async def agent_events() -> AsyncIterator[ProtocolEvent]:
            # The timeout lives here, in merge()'s pump task, which never suspends between items: a timeout around
            # the outer `yield`s would fire into Starlette's send() instead of the run.
            async with asyncio.timeout(settings.REQUEST_TIMEOUT_S):
                adapter.start()
                run = runner.run_async(
                    user_id=body.user_id,
                    session_id=session.id,
                    new_message=types.Content(role="user", parts=[types.Part(text=message)]),
                    state_delta={
                        "question": message,
                        "history": history_text(session.state),
                        "document_ids": _document_ids(session.state, body.document_ids),
                        # Only this message's documents, so the agent reads each one once (BL-011).
                        "turn_document_ids": list(dict.fromkeys(body.document_ids)),
                    },
                    run_config=RunConfig(streaming_mode=StreamingMode.SSE, max_llm_calls=settings.MAX_LLM_CALLS),
                )
                async with aclosing(run) as events:  # closing the generator cancels the ADK run
                    async for event in events:
                        for out in adapter.process(event):
                            yield out
            for out in adapter.finish():
                yield out

        # 3. Merged stream: thoughts, steps, answer text, heartbeats.
        async with aclosing(merge(agent_events(), narrator, heartbeat_s=settings.HEARTBEAT_S)) as merged:
            async for item in merged:
                yield PING if isinstance(item, Heartbeat) else to_sse(item)

        # 4. Sources actually cited, then the follow-up suggestion.
        answer = adapter.answer_text.strip()
        if not answer and not adapter.cards:
            log_event("empty_answer", level=logging.WARNING, **log_ctx, steps=len(adapter.steps))
            yield to_sse(TextEvent(delta=EMPTY_ANSWER))
            answer = EMPTY_ANSWER
            fallback = True
        else:
            fallback = False
        cited = adapter.cited_sources()
        yield to_sse(SourcesEvent(items=cited))

        suggestion, suggestion_usage = None, Usage()
        if answer and not fallback and services.genai_client is not None:
            suggestion, suggestion_usage = await suggest_next_prompt(
                services.genai_client,
                settings.LIGHT_MODEL,
                question=message,
                answer=answer,
                assistant=describe_assistant(spec.card(settings)),
                thinking_config=thinking_config(settings),
            )
        if suggestion:
            yield to_sse(SuggestionEvent(next_prompt=suggestion))

        usage = adapter.usage.add(narrator.usage).add(suggestion_usage)
        latency_ms = int((time.perf_counter() - started) * 1000)

        # The turn's model calls go to the backend before `done`, so AI Activity is current when the UI asks. Capped:
        # a slow or missing backend costs at most ACTIVITY_FLUSH_S and never fails the turn.
        try:
            await asyncio.wait_for(
                flush_activity(get_backend_client(), activity_turn, session.id, message_id), ACTIVITY_FLUSH_S
            )
        except TimeoutError:
            log_event("activity_not_stored", level=logging.WARNING, calls=len(activity_turn.calls), error="timeout")

        # 5. Persist the turn (steps/cards/sources/suggestion) so a reloaded chat can be rebuilt.
        await _save_turn(
            sessions,
            spec.id,
            body.user_id,
            session.id,
            message_id,
            {
                "question": message,
                "answer": answer,
                "steps": [s.model_dump(mode="json") for s in adapter.steps],
                "cards": [c.model_dump(mode="json") for c in adapter.cards],
                "sources": [s.model_dump(mode="json") for s in cited],
                "suggestion": suggestion,
                "created_at": now_iso(),
                "latency_ms": latency_ms,
            },
        )

        log_event(
            "chat_turn",
            **log_ctx,
            latency_ms=latency_ms,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            llm_calls=usage.llm_calls,
            sources=len(cited),
            cards=len(adapter.cards),
            not_found=not cited,
            thoughts=narrator.source,
        )
        yield to_sse(DoneEvent(message_id=message_id, usage=usage, latency_ms=latency_ms, model=settings.AGENT_MODEL))
    except asyncio.CancelledError:  # client disconnected: leaving closes merge(), which cancels the ADK run
        log_event("chat_cancelled", **log_ctx, latency_ms=int((time.perf_counter() - started) * 1000))
        raise
    except Exception as exc:
        error = _error_event(exc)
        log_event(
            "chat_failed",
            level=logging.ERROR,
            **log_ctx,
            code=error.code,
            error=type(exc).__name__,
            detail=str(exc)[:300],
        )
        yield to_sse(error)


def _document_ids(state: dict[str, Any], new_ids: list[str]) -> list[str]:
    """The session's attached documents: earlier ones plus this turn's, in order, without duplicates."""
    earlier = state.get("document_ids") or []
    return list(dict.fromkeys([*earlier, *new_ids]))


async def _save_turn(
    sessions: BaseSessionService, app_name: str, user_id: str, session_id: str, message_id: str, turn: dict[str, Any]
) -> None:
    """Append the turn to session state. Re-reads the session: the one from before the run is stale by now."""
    try:
        fresh = await sessions.get_session(app_name=app_name, user_id=user_id, session_id=session_id)
        if fresh is None:
            return
        event = Event(
            invocation_id=f"turn-{message_id}",
            author="api",
            actions=EventActions(state_delta={"turns": with_turn(fresh.state, message_id, turn)}),
        )
        await sessions.append_event(fresh, event)
    except Exception as exc:  # the answer was already streamed; losing history must not fail the turn
        log_event("save_turn_failed", level=logging.WARNING, error=type(exc).__name__, detail=str(exc)[:200])
