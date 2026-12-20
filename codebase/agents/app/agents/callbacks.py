"""ADK model callbacks that write one structured log record per model call (latency + tokens).

Attach to any LlmAgent: `before_model_callback=log_model_start, after_model_callback=log_model_end`.
They never modify the request or response (they return None).
"""

from __future__ import annotations

import time
from typing import Any

from app.core.config import get_settings
from app.core.logging import log_event
from app.services.activity import known_model, record_call

_started: dict[tuple[str, str], float] = {}
_MAX_PENDING = 2048


def _key(callback_context: Any) -> tuple[str, str]:
    return (
        str(getattr(callback_context, "invocation_id", "") or ""),
        str(getattr(callback_context, "agent_name", "") or ""),
    )


def log_model_start(callback_context: Any, llm_request: Any) -> None:
    if len(_started) > _MAX_PENDING:  # never grow without bound if an end callback was skipped
        _started.clear()
    _started[_key(callback_context)] = time.perf_counter()
    return None


def log_model_end(callback_context: Any, llm_response: Any) -> None:
    if getattr(llm_response, "partial", False):
        return None
    key = _key(callback_context)
    started = _started.pop(key, None)
    um = getattr(llm_response, "usage_metadata", None)
    settings = get_settings()
    latency_ms = int((time.perf_counter() - started) * 1000) if started else 0
    record_call(
        purpose="orchestrator",
        model=known_model(settings, getattr(llm_response, "model_version", None), settings.AGENT_MODEL),
        route="agent",
        reason="pick the tools and write the answer",
        latency_ms=latency_ms,
        input_tokens=getattr(um, "prompt_token_count", None) or 0,
        output_tokens=(getattr(um, "candidates_token_count", None) or 0)
        + (getattr(um, "thoughts_token_count", None) or 0),  # thinking is billed as output
        settings=settings,
    )
    log_event(
        "model_call",
        agent=key[1],
        model=getattr(llm_response, "model_version", None),
        latency_ms=latency_ms if started else None,
        input_tokens=getattr(um, "prompt_token_count", None),
        output_tokens=getattr(um, "candidates_token_count", None),
        thought_tokens=getattr(um, "thoughts_token_count", None),
        finish_reason=str(getattr(llm_response, "finish_reason", None) or ""),
        error_code=getattr(llm_response, "error_code", None),
    )
    return None
