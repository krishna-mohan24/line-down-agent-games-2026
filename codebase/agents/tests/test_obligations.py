"""contract_obligations and notice_draft (BL-004): verbatim-quote check, no invented clause, off-path refusal (F7),
idempotency key, and that nothing in the agent can send. Model responses are faked; the backend is mocked."""

import json
from types import SimpleNamespace

import httpx
import pytest
import respx

from app.agents.blast_radius import cards, obligations, tools
from app.agents.blast_radius.agent import build_root_agent
from app.clients import backend
from app.core.config import get_settings

BASE = "http://backend.test"
BRIGHT = {"id": "c-bright", "kind": "company", "name": "Brightline Stamping"}
SITE = {"id": "s-nr", "kind": "site", "name": "NorthRiver Aluminum"}
EXPOSED = {
    "site": {"query": "NorthRiver", "id": "s-nr", "name": "NorthRiver Aluminum"},
    "vehicle": None,
    "verdict": "exposed",
    "paths": [{"nodes": [SITE, BRIGHT, {"id": "p1", "kind": "part", "name": "Hood"}], "links": []}],
    "unknowns": [],
    "checked_vehicles": [],
}
NOT_EXPOSED = {**EXPOSED, "verdict": "not_exposed", "paths": []}
CLAUSE_72 = {
    "clause_no": "7.2",
    "heading": "Notice of supply disruption",
    "topics": ["notification"],
    "score": None,
    "body": "The Supplier shall notify the Buyer\nwithin 24 hours  of any event that is likely to disrupt supply.",
}
CLAUSES = {"contract": {"id": "k1", "title": "Apex Motors Standard Purchase Terms", "version": "2024-01"},
           "match": "topics", "items": [CLAUSE_72]}  # fmt: skip


class FakeGenai:
    """Fake google.genai client: returns `reply` (JSON text) and records every call's model."""

    def __init__(self, reply):
        self.reply, self.calls = reply, []
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content=self._generate))

    async def _generate(self, model, contents, config):
        self.calls.append(model)
        usage = SimpleNamespace(prompt_token_count=500, candidates_token_count=50, thoughts_token_count=0)
        return SimpleNamespace(parsed=None, text=self.reply, usage_metadata=usage)


def claims(*items):
    return json.dumps({"items": [{"supplier_id": "c-bright", "obligation": "Notify us", "clause_no": "7.2", **i}
                                 for i in items]})  # fmt: skip


@pytest.fixture(autouse=True)
async def fresh_client(monkeypatch):
    obligations._CACHE.clear()
    monkeypatch.setattr(backend, "BACKOFF_S", 0.0)
    monkeypatch.setattr(backend, "_client", backend.BackendClient(BASE, timeout_s=2.0))
    yield
    await backend.close_backend_client()


@pytest.fixture
def api():
    with respx.mock(base_url=BASE, assert_all_called=False) as router:
        yield router


def use_model(monkeypatch, reply):
    fake = FakeGenai(reply)
    monkeypatch.setattr(tools, "_genai_client", lambda: fake)
    return fake


async def test_a_paraphrased_quote_is_dropped_and_counted_a_verbatim_one_is_kept(api, monkeypatch):
    api.post("/api/graph/exposure").mock(return_value=httpx.Response(200, json=EXPOSED))
    api.get("/api/contracts/clauses").mock(return_value=httpx.Response(200, json=CLAUSES))
    fake = use_model(
        monkeypatch,
        claims(
            {"quote": "within 24 hours of any event that is likely to disrupt supply."},  # whitespace differs: ok
            {"quote": "must tell us inside one day about any disruption"},  # paraphrase
            {"quote": "within 24 hours", "clause_no": "9.9"},  # a clause the supplier's terms don't have
        ),
    )
    result = await obligations.contract_obligations("NorthRiver")

    assert fake.calls == [get_settings().STRONG_MODEL]
    assert result["dropped_unverified"] == 2
    assert [(i["clause_no"], i["verified"], i["supplier"]["name"]) for i in result["items"]] == [
        ("7.2", True, "Brightline Stamping")
    ]
    assert result["items"][0]["quote"] == "within 24 hours of any event that is likely to disrupt supply."
    assert result["items"][0]["heading"] == "Notice of supply disruption"
    # topics asked for but absent from the terms are reported, never filled in
    assert {n["topic"] for n in result["no_clause"]} == {"recovery", "force_majeure", "cover"}
    assert [c.kind for c in cards.extract_cards("contract_obligations", result)] == ["obligations"]


async def test_suppliers_with_the_same_terms_are_asked_once_and_each_gets_the_verified_items(api, monkeypatch):
    corvan = {"id": "c-corvan", "kind": "company", "name": "Corvan Castings"}
    two = {**EXPOSED, "paths": [*EXPOSED["paths"], {"nodes": [SITE, corvan], "links": []}]}
    api.post("/api/graph/exposure").mock(return_value=httpx.Response(200, json=two))
    api.get("/api/contracts/clauses").mock(return_value=httpx.Response(200, json=CLAUSES))
    fake = use_model(monkeypatch, claims({"quote": "within 24 hours  of any event"}))
    result = await obligations.contract_obligations("NorthRiver")
    assert len(fake.calls) == 1
    assert [i["supplier"]["name"] for i in result["items"]] == ["Brightline Stamping", "Corvan Castings"]
    assert result["dropped_unverified"] == 0


async def test_a_second_ask_uses_the_cache_and_a_changed_clause_body_does_not(api, monkeypatch):
    api.post("/api/graph/exposure").mock(return_value=httpx.Response(200, json=EXPOSED))
    lookup = api.get("/api/contracts/clauses").mock(return_value=httpx.Response(200, json=CLAUSES))
    fake = use_model(monkeypatch, claims({"quote": "within 24 hours  of any event"}))

    first = await obligations.contract_obligations("NorthRiver")
    second = await obligations.contract_obligations("NorthRiver")
    assert len(fake.calls) == 1 and second["items"] == first["items"] and "cache_hits" not in second

    changed = {**CLAUSES, "items": [{**CLAUSE_72, "body": CLAUSE_72["body"].replace("24 hours", "12 hours")}]}
    lookup.mock(return_value=httpx.Response(200, json=changed))
    third = await obligations.contract_obligations("NorthRiver")  # the old quote is gone from the body
    assert len(fake.calls) == 2 and third["items"] == [] and third["dropped_unverified"] == 1


async def test_no_confirmed_exposure_means_no_obligations_and_no_model_call(api, monkeypatch):
    api.post("/api/graph/exposure").mock(return_value=httpx.Response(200, json=NOT_EXPOSED))
    fake = use_model(monkeypatch, claims({"quote": "invented"}))
    result = await obligations.contract_obligations("NorthRiver")
    assert result["suppliers"] == [] and result["items"] == [] and "no confirmed exposure" in result["note"]
    assert fake.calls == [] and cards.extract_cards("contract_obligations", result) == []


async def test_a_right_the_terms_dont_contain_returns_no_clause_and_makes_no_model_call(api, monkeypatch):
    api.post("/api/graph/exposure").mock(return_value=httpx.Response(200, json=EXPOSED))
    lookup = api.get("/api/contracts/clauses").mock(
        return_value=httpx.Response(200, json={**CLAUSES, "match": "none", "items": []})
    )
    fake = use_model(monkeypatch, claims({"quote": "we may terminate for convenience"}))
    result = await obligations.contract_obligations("NorthRiver", question="can we terminate for convenience")

    assert fake.calls == []
    assert result["items"] == [] and result["no_clause"][0]["topic"] == "can we terminate for convenience"
    params = lookup.calls[0].request.url.params
    assert params["q"] == "can we terminate for convenience" and "topics" not in params
    assert [c.kind for c in cards.extract_cards("contract_obligations", result)] == ["obligations"]


def notice_mocks(api, monkeypatch, notice_status=201, notice_body=None):
    match = {"id": "c-bright", "name": "Brightline Stamping", "score": 0.9}
    api.get("/api/entities/resolve").mock(
        return_value=httpx.Response(200, json={"items": [{"q": "Brightline", "matches": [match]}]})
    )
    api.post("/api/graph/exposure").mock(return_value=httpx.Response(200, json=EXPOSED))
    api.get("/api/contracts/clauses").mock(return_value=httpx.Response(200, json=CLAUSES))
    fake = use_model(monkeypatch, "Dear Brightline Stamping, under Clause 7.2 you shall notify us within 24 hours.")
    post = api.post("/api/notices").mock(return_value=httpx.Response(notice_status, json=notice_body or {}))
    return fake, post


async def test_the_notice_is_posted_as_a_draft_with_the_specified_idempotency_key(api, monkeypatch):
    notice = {"id": "n1", "body": "x", "status": "draft", "supplier": {"id": "c-bright", "name": "Brightline Stamping"}}
    fake, post = notice_mocks(api, monkeypatch, 201, notice)
    context = SimpleNamespace(state={}, session=SimpleNamespace(id="sess-1"))
    result = await obligations.notice_draft("NorthRiver", "Brightline", ["7.2", "7.2"], tool_context=context)

    assert {k: v for k, v in result.items() if k != "assistant_note"} == notice and fake.calls == [
        get_settings().AGENT_MODEL
    ]
    sent = json.loads(post.calls[0].request.content)
    assert sent["idempotency_key"] == "sess-1:c-bright:7.2" and sent["clause_nos"] == ["7.2"]
    assert sent["supplier_id"] == "c-bright" and sent["site"] == "NorthRiver" and sent["session_id"] == "sess-1"
    assert sent["body"].rstrip().endswith("This is a draft pending approval. It has not been sent.")
    # the model is told the one wording for next steps; the card never shows that field
    assert "approve it in the card" in result["assistant_note"] and "never sends it" in result["assistant_note"]
    [card] = cards.extract_cards("notice_draft", result)
    assert card.kind == "notice_draft" and "assistant_note" not in card.data
    assert obligations.idempotency_key("s", "u", ["9.1", "11.1", "7.2"]) == "s:u:11.1,7.2,9.1"


async def test_an_off_path_supplier_is_refused_with_a_hint_and_no_card(api, monkeypatch):
    err = {"error": {"code": "supplier_not_on_confirmed_path", "message": "not on a path"}}
    notice_mocks(api, monkeypatch, 422, err)
    result = await obligations.notice_draft("NorthRiver", "Brightline", ["7.2"], tool_context=SimpleNamespace(state={}))

    assert result["error"]["code"] == "supplier_not_on_confirmed_path"
    assert "No notice can be drafted" in result["hint"] and "another site" in result["hint"]
    assert cards.extract_cards("notice_draft", result) == []


async def test_a_supplier_off_the_confirmed_path_is_refused_before_any_model_call_or_post(api, monkeypatch):
    fake, post = notice_mocks(api, monkeypatch, 201, {})
    api.post("/api/graph/exposure").mock(return_value=httpx.Response(200, json=NOT_EXPOSED))
    result = await obligations.notice_draft("NorthRiver", "Brightline", ["7.2"], tool_context=SimpleNamespace(state={}))
    assert result["error"]["code"] == "supplier_not_on_confirmed_path" and "No notice can be drafted" in result["hint"]
    assert fake.calls == [] and post.call_count == 0


def test_the_agent_has_no_tool_that_can_send_anything():
    names = [getattr(t, "__name__", str(t)) for t in build_root_agent(get_settings()).tools]
    assert "contract_obligations" in names and "notice_draft" in names
    assert not [n for n in names if any(w in n.lower() for w in ("send", "mail", "deliver", "dispatch"))]
