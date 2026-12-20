"""Model-call records for AI Activity (BL-006): pricing, the all-strong baseline, BR10 routing as recorded, and that a
backend failure never reaches the turn."""

import httpx
import pytest
import respx

from app.core.config import Settings
from app.services import activity
from app.services.activity import flush, price, record_call, start_turn
from tests.test_doc_extract import BASE, SETTINGS, FakeGenai, api, document, fresh_client, link, run  # noqa: F401

PRICES = Settings(AGENT_MODEL="flash", LIGHT_MODEL="lite", STRONG_MODEL="pro")


def test_price_is_the_tokens_at_list_price_and_the_baseline_is_the_same_tokens_at_the_strong_model():
    s = Settings()
    cost, baseline = price(s, s.AGENT_MODEL, 1_000_000, 1_000_000)
    assert (cost, baseline) == (2.8, 14.0)  # (0.30 + 2.50) vs (2.00 + 12.00) per 1M tokens
    assert price(s, s.STRONG_MODEL, 1000, 100) == (0.0032, 0.0032)  # a strong call saves nothing


def test_an_unpriced_model_counts_zero_and_is_still_recorded():
    turn = start_turn()
    record_call(purpose="x", model="unknown", route="r", reason="why", latency_ms=5, input_tokens=10, output_tokens=2)
    (call,) = turn.calls
    assert (call.cost_usd, call.baseline_cost_usd) == (0.0, 0.0)


def test_outside_a_turn_nothing_is_recorded():
    activity._current.set(None)
    record_call(purpose="x", model="m", route="r", reason="why", latency_ms=1, input_tokens=1, output_tokens=1)


def test_a_turn_records_at_most_100_calls():
    turn = start_turn()
    for _ in range(105):
        record_call(purpose="x", model="m", route="r", reason="why", latency_ms=1, input_tokens=1, output_tokens=1)
    assert len(turn.calls) == activity.MAX_PER_TURN


async def test_documents_are_routed_by_br10_and_the_records_say_so(api):  # noqa: F811 (AC3, g16)
    document(api, 2)
    fake = FakeGenai(
        {1: "typed", 2: "handwritten"},
        {(1, "flash"): [link()], (2, "pro"): [link("Pellworth Silicon", "Corvan Castings", "AL-XMBR-T1")]},
    )
    turn = start_turn()
    await run(fake)

    by_page = {(c.purpose, c.route): c for c in turn.calls}
    assert by_page[("doc_triage", "light")].model == "lite"
    assert by_page[("doc_extract", "typed")].model == "flash"
    assert by_page[("doc_extract", "handwritten")].model == "pro"
    assert all(c.reason and c.latency_ms >= 0 and c.input_tokens == 1000 for c in turn.calls)
    typed, hand = by_page[("doc_extract", "typed")], by_page[("doc_extract", "handwritten")]
    assert typed.cost_usd < typed.baseline_cost_usd and hand.cost_usd == hand.baseline_cost_usd
    assert not any(c.escalated for c in turn.calls)


async def test_an_escalation_is_recorded_as_escalated(api):  # noqa: F811
    document(api, 1)
    bad = link(quote="invented words")  # not in the page text: fails validation, so the page escalates once
    fake = FakeGenai({1: "typed"}, {(1, "flash"): [bad], (1, "pro"): [link()]})
    turn = start_turn()
    await run(fake)
    extracts = [c for c in turn.calls if c.purpose == "doc_extract"]
    assert [(c.model, c.escalated) for c in extracts] == [("flash", False), ("pro", True)]


class _Backend:
    def __init__(self, error=None):
        self.error, self.sent = error, []

    async def post_activity(self, session_id, message_id, calls):
        if self.error:
            raise self.error
        self.sent.append((session_id, message_id, calls))


async def test_flush_sends_one_batch_and_skips_an_empty_turn():
    turn = start_turn()
    backend = _Backend()
    await flush(backend, turn, "s", "m")
    assert backend.sent == []
    record_call(purpose="x", model="m", route="r", reason="why", latency_ms=1, input_tokens=1, output_tokens=1)
    record_call(purpose="y", model="m", route="r", reason="why", latency_ms=1, input_tokens=1, output_tokens=1)
    await flush(backend, turn, "s", "m")
    (session_id, message_id, calls), = backend.sent
    assert (session_id, message_id, len(calls)) == ("s", "m", 2)
    assert set(calls[0]) >= {"id", "purpose", "model", "route", "reason", "escalated", "latency_ms", "cost_usd"}


async def test_a_backend_that_fails_never_fails_the_turn():
    turn = start_turn()
    record_call(purpose="x", model="m", route="r", reason="why", latency_ms=1, input_tokens=1, output_tokens=1)
    await flush(_Backend(error=RuntimeError("down")), turn, "s", "m")  # no exception


async def test_the_client_posts_the_batch_to_the_backend(fresh_client):  # noqa: F811
    from app.clients import backend

    with respx.mock(base_url=BASE) as router:
        route = router.post("/api/activity").mock(return_value=httpx.Response(201, json={"stored": 1}))
        await backend.get_backend_client().post_activity("s", "m", [{"id": "1"}])
    assert route.called and route.calls[0].request.content


@pytest.mark.parametrize("model", ["gemini-3.5-flash-001", "gemini-3.5-flash"])
def test_a_reported_model_version_maps_to_the_configured_model(model):
    s = Settings()
    assert activity.known_model(s, model, "other") == "gemini-3.5-flash"
    assert activity.known_model(s, None, "other") == "other"
