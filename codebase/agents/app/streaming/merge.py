"""merge(): one ordered async stream of protocol events from the agent run and the thought narrator.

* Both sources are pumped into one `asyncio.Queue` by background tasks, so a thought can be released while the agent
  is busy in a long tool call, and agent events are never delayed by the narrator.
* A `Heartbeat` is yielded whenever nothing happened for `heartbeat_s` (the API turns it into the `: ping` comment).
* The narrator is closed at the first `text` event or when the agent stream ends, so no thought follows the answer;
  a thought already queued behind the first `text` is dropped.
* If the agent stream raises, the error is re-raised to the caller after both tasks are cancelled.
* If the consumer stops iterating (e.g. the client disconnected), the `finally` block cancels both tasks, which
  cancels the ADK run.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from dataclasses import dataclass

from app.streaming.narrator import ThoughtNarrator
from app.streaming.protocol import ProtocolEvent, TextEvent, ThoughtEvent


@dataclass(frozen=True)
class Heartbeat:
    """Yielded when the stream was idle for `heartbeat_s`; render it as the SSE `: ping` comment."""


@dataclass(frozen=True)
class _End:
    source: str


@dataclass(frozen=True)
class _Failure:
    error: Exception


async def merge(
    agent_events: AsyncIterator[ProtocolEvent],
    narrator: ThoughtNarrator | None = None,
    *,
    heartbeat_s: float = 15.0,
) -> AsyncIterator[ProtocolEvent | Heartbeat]:
    queue: asyncio.Queue[object] = asyncio.Queue()

    async def pump(source: AsyncIterator[ProtocolEvent], name: str) -> None:
        try:
            async for item in source:
                queue.put_nowait(item)
        except Exception as exc:  # forwarded to the consumer (cancellation is not an Exception and propagates)
            queue.put_nowait(_Failure(exc))
        finally:
            queue.put_nowait(_End(name))

    tasks = [asyncio.create_task(pump(agent_events, "agent"), name="merge-agent")]
    if narrator is not None:
        narrator.start()
        tasks.append(asyncio.create_task(pump(narrator.events(), "narrator"), name="merge-narrator"))
    open_sources = len(tasks)
    text_started = False

    try:
        while open_sources:
            try:
                item = await asyncio.wait_for(queue.get(), heartbeat_s)
            except TimeoutError:
                yield Heartbeat()
                continue
            if isinstance(item, _End):
                open_sources -= 1
                if item.source == "agent" and narrator is not None:
                    narrator.close()
                continue
            if isinstance(item, _Failure):
                raise item.error
            if isinstance(item, TextEvent):
                text_started = True
                if narrator is not None:
                    narrator.close()
            elif isinstance(item, ThoughtEvent) and text_started:
                continue
            yield item  # type: ignore[misc]
    finally:
        if narrator is not None:
            narrator.close()
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
