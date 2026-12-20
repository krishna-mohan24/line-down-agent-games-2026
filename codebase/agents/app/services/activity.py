"""Model-call records for the AI Activity screen (BL-006; BR10, ADR 004, 012).

Every model call of a chat turn is recorded here: the orchestrator's calls (ADK callback), the document triage and
extraction, the clause matching and notice drafting, the thought plan and the follow-up suggestion. One batch per turn
is sent to the backend (`POST /api/activity`) once the answer is complete, and **never fails or delays the turn**: a
backend that is down only means the screen shows fewer calls.

Costs are ESTIMATES: the call's tokens at `Settings.model_prices` (Vertex AI list prices, not a bill). The baseline is
the same tokens priced at STRONG_MODEL ("every call goes to the strong model"). A model with no price counts 0 for
both, and the call is still listed.

The recorder is per turn and found through a context variable, so the callbacks and tools that run inside the turn
need no extra arguments. Outside a turn (tests, scripts) `record_call` does nothing.
"""

from __future__ import annotations

import logging
import uuid
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from typing import Any

from app.core.config import Settings, get_settings
from app.core.logging import log_event


@dataclass
class CallRecord:
    purpose: str
    model: str
    route: str
    reason: str
    escalated: bool
    input_tokens: int
    output_tokens: int
    latency_ms: int
    cost_usd: float
    baseline_cost_usd: float
    id: str = field(default_factory=lambda: str(uuid.uuid4()))


class TurnActivity:
    """The calls of one turn, in the order they finished."""

    def __init__(self) -> None:
        self.calls: list[CallRecord] = []


_current: ContextVar[TurnActivity | None] = ContextVar("turn_activity", default=None)
MAX_PER_TURN = 100  # the backend's batch limit; a runaway turn records the first 100


def start_turn() -> TurnActivity:
    turn = TurnActivity()
    _current.set(turn)
    return turn


def price(settings: Settings, model: str, tokens_in: int, tokens_out: int) -> tuple[float, float]:
    """(estimated cost, the same tokens at the strong model) in USD."""

    def cost(prices: tuple[float, float] | None) -> float:
        return 0.0 if prices is None else (tokens_in * prices[0] + tokens_out * prices[1]) / 1_000_000

    prices = settings.model_prices
    if model not in prices:  # no price, no claim: counting only the baseline would inflate the saving
        return 0.0, 0.0
    return round(cost(prices[model]), 6), round(cost(prices.get(settings.STRONG_MODEL)), 6)


def known_model(settings: Settings, reported: str | None, default: str) -> str:
    """The configured model a response's `model_version` belongs to (it may carry a suffix), else `default`."""
    for name in settings.model_prices:
        if reported and reported.startswith(name):
            return name
    return default


def record_call(
    *,
    purpose: str,
    model: str,
    route: str,
    reason: str,
    latency_ms: int,
    input_tokens: int,
    output_tokens: int,
    escalated: bool = False,
    settings: Settings | None = None,
) -> None:
    """Add one finished model call to the current turn. `output_tokens` includes thinking tokens (billed as output)."""
    turn = _current.get()
    if turn is None or len(turn.calls) >= MAX_PER_TURN:
        return
    cost, baseline = price(settings or get_settings(), model, input_tokens, output_tokens)
    turn.calls.append(
        CallRecord(
            purpose=purpose,
            model=model,
            route=route,
            reason=reason[:300],
            escalated=escalated,
            input_tokens=max(0, input_tokens),
            output_tokens=max(0, output_tokens),
            latency_ms=max(0, latency_ms),
            cost_usd=cost,
            baseline_cost_usd=baseline,
        )
    )


async def flush(backend: Any, turn: TurnActivity, session_id: str, message_id: str) -> None:
    """Send the turn's calls in one batch. Swallows every failure (logged): the turn is already answered."""
    if not turn.calls:
        return
    try:
        await backend.post_activity(session_id, message_id, [asdict(c) for c in turn.calls])
    except Exception as exc:
        log_event("activity_not_stored", level=logging.WARNING, calls=len(turn.calls), error=type(exc).__name__)
