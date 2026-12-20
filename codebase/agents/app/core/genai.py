"""Google Gen AI client for the small "light model" calls (thought plan, follow-up suggestion), and the thinking
config every model call uses.

The ADK agents create their own clients from the same environment variables (GOOGLE_GENAI_USE_VERTEXAI,
GOOGLE_CLOUD_PROJECT, GOOGLE_CLOUD_LOCATION). Auth is Application Default Credentials; no API keys.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import aclosing
from typing import Any, ClassVar

from google import genai
from google.adk.models import Gemini, LlmRequest, LlmResponse
from google.genai import types

from app.core.config import Settings
from app.core.logging import log_event


def make_genai_client(settings: Settings) -> genai.Client:
    """Always Vertex AI. Created once at startup (see main.py) and shared by all requests."""
    return genai.Client(
        vertexai=True, project=settings.GOOGLE_CLOUD_PROJECT or None, location=settings.GOOGLE_CLOUD_LOCATION
    )


# Retry rate limits (429) and transient server errors with exponential backoff: 1 s, 2 s, 4 s (plus jitter).
MODEL_RETRY = types.HttpRetryOptions(
    attempts=4, initial_delay=1.0, max_delay=8.0, exp_base=2.0, http_status_codes=[429, 500, 502, 503, 504]
)


_MALFORMED = ("MALFORMED_RESPONSE", "MALFORMED_FUNCTION_CALL")


def _is_malformed(response: Any) -> bool:
    code = str(getattr(response, "error_code", None) or getattr(response, "finish_reason", None) or "")
    return any(m in code for m in _MALFORMED)


def _has_content(response: Any) -> bool:
    content = getattr(response, "content", None)
    return bool(content and getattr(content, "parts", None))


class ResilientGemini(Gemini):
    """ADK's Gemini with two protections the HTTP retry policy (429/5xx) doesn't cover. Nothing of an attempt reaches
    the caller until that attempt is chosen, so no tool runs twice and no text is duplicated.

    * **Stuck call → hedged request.** Measured 2026-12-18: raw Vertex streaming calls usually send a first chunk in
      about 1 s, but some send none for 8-77 s and then succeed. Waiting and retrying in turn cost 8 s per stall
      (QA Q6: first-text p95 26 s). Instead: if no first chunk arrives within `HEDGE_AFTER_S`, a second identical
      request starts in parallel and whichever sends a first chunk first wins; the other is cancelled. If both are
      still silent at `LAST_ATTEMPT_AFTER_S`, the older one is cancelled and a third, last attempt starts (never more
      than 2 in flight). The last wait has no timeout of its own: the turn's cap (REQUEST_TIMEOUT_S) bounds it.
      A hedge only fires on a stall, so a normal call costs nothing extra; each hedge is logged as `model_hedge`.
    * **Malformed response** (`MALFORMED_RESPONSE` / `MALFORMED_FUNCTION_CALL`, no content yet) → retry once, without
      streaming. Measured 2026-12-18: 4 of 8 SSE calls came back malformed on one question, 0 of 8 non-streaming.
    """

    HEDGE_AFTER_S: ClassVar[float] = 2.5
    LAST_ATTEMPT_AFTER_S: ClassVar[float] = 10.0
    MALFORMED_RETRIES: ClassVar[int] = 1

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        malformed_left = self.MALFORMED_RETRIES
        while True:
            # ADK's request preprocessing is idempotent, so the same request can be sent again (or twice at once).
            responses, first = await self._first_chunk(llm_request, stream)
            async with aclosing(responses):
                response = first
                if (
                    malformed_left > 0
                    and response is not None
                    and _is_malformed(response)
                    and not _has_content(response)
                ):
                    malformed_left -= 1
                    stream = False  # the malformed responses came from streaming calls (see above)
                    log_event("model_retry", level=logging.WARNING, model=self.model, reason="malformed_response")
                    continue
                while response is not None:
                    yield response
                    response = await anext(responses, None)
            return

    async def _first_chunk(self, llm_request: LlmRequest, stream: bool) -> tuple[AsyncGenerator[LlmResponse], Any]:
        """Runs attempts (hedged on a stall) until one yields its first response; returns (its stream, that response).
        Every other attempt is cancelled and closed before anything is returned. If an attempt fails while another is
        still running, the other one carries on; the error is raised only when no attempt is left."""
        loop = asyncio.get_running_loop()
        started = loop.time()
        attempts: dict[asyncio.Task, tuple[int, AsyncGenerator[LlmResponse]]] = {}
        launched = 0

        async def first(gen: AsyncGenerator[LlmResponse]) -> Any:
            return await anext(gen, None)

        def launch() -> None:
            nonlocal launched
            launched += 1
            gen = super(ResilientGemini, self).generate_content_async(llm_request, stream)
            attempts[asyncio.create_task(first(gen))] = (launched, gen)

        async def drop(task: asyncio.Task) -> None:
            _, gen = attempts.pop(task)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await gen.aclose()

        launch()
        try:
            while True:
                if launched == 1:
                    timeout: float | None = self.HEDGE_AFTER_S
                elif launched == 2:
                    timeout = max(0.0, started + self.LAST_ATTEMPT_AFTER_S - loop.time())
                else:
                    timeout = None  # the last attempt: the turn's cap bounds it
                done, _ = await asyncio.wait(attempts, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
                if not done:
                    if launched == 2:  # both silent: replace the older one with the last attempt
                        await drop(min(attempts, key=lambda t: attempts[t][0]))
                    launch()
                    log_event(
                        "model_hedge",
                        level=logging.WARNING,
                        model=self.model,
                        reason="no_first_chunk",
                        attempt=launched,
                        after_ms=int((loop.time() - started) * 1000),
                    )
                    continue
                winner = next((t for t in done if not t.cancelled() and t.exception() is None), None)
                if winner is None:
                    task = next(iter(done))
                    error = task.exception()
                    await drop(task)
                    if not attempts:
                        raise error  # type: ignore[misc]
                    continue
                n, gen = attempts.pop(winner)
                for other in list(attempts):
                    await drop(other)
                if launched > 1:
                    log_event(
                        "model_hedge_won",
                        model=self.model,
                        attempts=launched,
                        winner=n,
                        latency_ms=int((loop.time() - started) * 1000),
                    )
                return gen, winner.result()
        except BaseException:
            for task in list(attempts):
                await drop(task)
            raise


def gemini(model: str) -> Gemini:
    """The model for an ADK agent: a pinned Gemini version with retries on 429/5xx (a busy model is common), on a
    stuck call and on a malformed response (see ResilientGemini)."""
    return ResilientGemini(model=model, retry_options=MODEL_RETRY)


def thinking_config(settings: Settings) -> types.ThinkingConfig | None:
    """Minimal thinking and no thought summaries, so no call pays for thought tokens. None if disabled by config."""
    level = settings.THINKING_LEVEL.strip().upper()
    if not level:
        return None
    return types.ThinkingConfig(thinking_level=level, include_thoughts=False)
