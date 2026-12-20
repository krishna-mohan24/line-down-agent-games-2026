import asyncio

import pytest

from app.streaming.merge import Heartbeat, merge
from app.streaming.narrator import PlannedThought, ThoughtNarrator
from app.streaming.protocol import TextEvent, ThoughtEvent
from app.streaming.stages import Signal
from tests.fakes import FIXTURE_STAGES as STAGES


class InstantGenerator:
    async def generate(self, question, stages):
        return [PlannedThought(stage=s.id, text=f"{s.id} line") for s in stages]


async def test_thoughts_interleave_and_stop_at_first_text():
    narrator = ThoughtNarrator(InstantGenerator(), STAGES, question="q", min_gap_s=0.0, trickle_s=0.01)

    async def agent():
        narrator.signal(Signal("run_start"))
        await asyncio.sleep(0.05)
        narrator.signal(Signal("answer_start", name="writer"))
        yield TextEvent(delta="Hi")
        await asyncio.sleep(0.05)
        yield TextEvent(delta=" there")

    items = [item async for item in merge(agent(), narrator, heartbeat_s=5)]
    kinds = [type(i).__name__ for i in items]
    assert kinds[0] == "ThoughtEvent"
    first_text = kinds.index("TextEvent")
    assert all(not isinstance(i, ThoughtEvent) for i in items[first_text:])
    assert [i.delta for i in items if isinstance(i, TextEvent)] == ["Hi", " there"]


async def test_heartbeat_when_idle():
    async def agent():
        await asyncio.sleep(0.12)
        yield TextEvent(delta="x")

    items = [item async for item in merge(agent(), None, heartbeat_s=0.05)]
    assert any(isinstance(i, Heartbeat) for i in items)
    assert isinstance(items[-1], TextEvent)


async def test_agent_error_is_reraised():
    async def agent():
        yield TextEvent(delta="x")
        raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        async for _ in merge(agent(), None, heartbeat_s=5):
            pass


async def test_consumer_stop_cancels_agent():
    cancelled = asyncio.Event()

    async def agent():
        try:
            yield TextEvent(delta="x")
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    stream = merge(agent(), None, heartbeat_s=5)
    assert isinstance(await anext(stream), TextEvent)
    await stream.aclose()
    await asyncio.wait_for(cancelled.wait(), 1.0)
