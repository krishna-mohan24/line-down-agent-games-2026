"""ResilientGemini: one retry on a malformed response, a hedged request on a stuck call, never after output was
yielded, and nothing from a losing attempt reaches the caller."""

import asyncio
from types import SimpleNamespace

import pytest
from google.adk.models import Gemini

from app.core.genai import ResilientGemini


def ok(text="Answer."):
    return SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(text=text)]), error_code=None)


MALFORMED = SimpleNamespace(content=None, error_code="MALFORMED_RESPONSE", finish_reason="MALFORMED_RESPONSE")


FLIGHT = SimpleNamespace(now=0, peak=0)  # attempts running at once


@pytest.fixture
def fake_model(monkeypatch):
    FLIGHT.now = FLIGHT.peak = 0
    """Each call of the parent Gemini.generate_content_async plays the next script: a list of responses or 'hang'."""
    scripts, calls = [], []

    async def fake(self, llm_request, stream=False):
        script = scripts[len(calls)]
        calls.append((llm_request, stream))
        FLIGHT.now += 1
        FLIGHT.peak = max(FLIGHT.peak, FLIGHT.now)
        try:
            if script == "hang":
                await asyncio.sleep(10)
            if isinstance(script, tuple):  # ("slow", seconds, responses)
                await asyncio.sleep(script[1])
                script = script[2]
            for response in script:
                yield response
        finally:
            FLIGHT.now -= 1

    monkeypatch.setattr(Gemini, "generate_content_async", fake)
    return scripts, calls


async def collect(model, request="req"):
    return [r async for r in model.generate_content_async(request, stream=True)]


async def test_malformed_response_is_retried_once_with_the_same_request(fake_model):
    scripts, calls = fake_model
    scripts += [[MALFORMED], [ok()]]
    out = await collect(ResilientGemini(model="m"))
    assert [r.content.parts[0].text for r in out] == ["Answer."]
    assert calls == [("req", True), ("req", False)]  # the retry doesn't stream


async def test_malformed_twice_reaches_the_caller(fake_model):
    scripts, calls = fake_model
    scripts += [[MALFORMED], [MALFORMED]]
    out = await collect(ResilientGemini(model="m"))
    assert out == [MALFORMED] and len(calls) == 2


async def test_no_retry_after_output_was_yielded(fake_model):
    scripts, calls = fake_model
    scripts += [[ok("Partial "), MALFORMED]]
    out = await collect(ResilientGemini(model="m"))
    assert out[-1] is MALFORMED and len(calls) == 1


def texts(out):
    return [r.content.parts[0].text for r in out]


@pytest.fixture
def fast_hedge(monkeypatch):
    monkeypatch.setattr(ResilientGemini, "HEDGE_AFTER_S", 0.05)
    monkeypatch.setattr(ResilientGemini, "LAST_ATTEMPT_AFTER_S", 0.2)


async def test_a_quick_first_chunk_sends_no_hedge(fake_model, fast_hedge):
    scripts, calls = fake_model
    scripts += [[ok()]]
    assert texts(await collect(ResilientGemini(model="m"))) == ["Answer."] and len(calls) == 1


async def test_a_stalled_call_is_hedged_and_the_fast_one_wins(fake_model, fast_hedge):
    scripts, calls = fake_model
    scripts += ["hang", [ok("From the hedge.")]]
    out = await asyncio.wait_for(collect(ResilientGemini(model="m")), timeout=2)
    assert texts(out) == ["From the hedge."]  # nothing from the stalled attempt
    assert calls == [("req", True), ("req", True)]


async def test_a_slow_first_attempt_still_wins_and_the_hedge_is_dropped(fake_model, fast_hedge):
    scripts, calls = fake_model
    scripts += [("slow", 0.1, [ok("First "), ok("attempt.")]), "hang"]
    out = await asyncio.wait_for(collect(ResilientGemini(model="m")), timeout=2)
    assert texts(out) == ["First ", "attempt."] and len(calls) == 2 and FLIGHT.now == 0


async def test_both_stalled_starts_one_last_attempt_with_at_most_two_in_flight(fake_model, fast_hedge):
    scripts, calls = fake_model
    scripts += ["hang", "hang", [ok("Third.")]]
    out = await asyncio.wait_for(collect(ResilientGemini(model="m")), timeout=2)
    assert texts(out) == ["Third."] and len(calls) == 3
    assert FLIGHT.peak == 2 and FLIGHT.now == 0  # the stalled ones were cancelled
