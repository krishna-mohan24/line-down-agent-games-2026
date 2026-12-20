"""Model-call records for the AI Activity screen (BL-006). Needs Postgres (see conftest.py)."""

import uuid

from ag_common.models import ModelCall
from sqlalchemy import func, select, text

from tests.support import run as _run


def _call(**over):
    base = {
        "id": str(uuid.uuid4()),
        "purpose": "doc_extract",
        "model": "gemini-3.5-flash",
        "route": "typed",
        "reason": "typed page: fast model",
        "escalated": False,
        "input_tokens": 1000,
        "output_tokens": 200,
        "latency_ms": 3000,
        "cost_usd": 0.001,
        "baseline_cost_usd": 0.005,
    }
    return base | over


def _post(client, calls, session_id="s1", message_id="m1"):
    return client.post("/api/activity", json={"session_id": session_id, "message_id": message_id, "calls": calls})


def _clean(client):
    _run(lambda s: s.execute(text("TRUNCATE model_calls")))


def test_post_stores_calls_and_get_returns_them_with_totals(client):  # AC1, AC2
    _clean(client)
    strong = _call(model="gemini-3.1-pro-preview", route="handwritten", reason="handwritten page: strong model",
                   cost_usd=0.01, baseline_cost_usd=0.01, input_tokens=2000, output_tokens=400, latency_ms=9000)
    r = _post(client, [_call(), strong])
    assert r.status_code == 201 and r.json() == {"stored": 2}

    page = client.get("/api/activity", params={"session_id": "s1"}).json()
    assert [c["route"] for c in page["items"]] == ["typed", "handwritten"]
    assert {"model", "reason", "latency_ms", "cost_usd", "baseline_cost_usd"} <= set(page["items"][0])
    assert page["totals"] == {
        "calls": 2, "input_tokens": 3000, "output_tokens": 600, "latency_ms": 12000, "cost_usd": 0.011,
        "baseline_cost_usd": 0.015, "saving_usd": 0.004, "saving_pct": 26.7, "estimated": True,
    }
    assert page["next_cursor"] is None


def test_a_call_id_sent_twice_is_stored_once(client):
    _clean(client)
    call = _call()
    assert _post(client, [call]).json() == {"stored": 1}
    assert _post(client, [call]).json() == {"stored": 0}
    assert _run(lambda s: s.scalar(select(func.count()).select_from(ModelCall))) == 1


def test_sessions_do_not_see_each_other(client):
    _clean(client)
    _post(client, [_call()], session_id="a")
    _post(client, [_call(), _call()], session_id="b")
    assert client.get("/api/activity", params={"session_id": "a"}).json()["totals"]["calls"] == 1
    assert client.get("/api/activity", params={"session_id": "b"}).json()["totals"]["calls"] == 2
    empty = client.get("/api/activity", params={"session_id": "none"}).json()
    assert empty["items"] == [] and empty["totals"]["calls"] == 0 and empty["totals"]["saving_pct"] is None


def test_paging_keeps_the_totals_of_the_whole_session(client):
    _clean(client)
    _post(client, [_call(cost_usd=0.001, baseline_cost_usd=0.002) for _ in range(5)])
    first = client.get("/api/activity", params={"session_id": "s1", "limit": 2}).json()
    assert len(first["items"]) == 2 and first["next_cursor"] == "2" and first["totals"]["calls"] == 5
    second = client.get("/api/activity", params={"session_id": "s1", "limit": 2, "cursor": "2"}).json()
    last = client.get("/api/activity", params={"session_id": "s1", "limit": 2, "cursor": "4"}).json()
    assert len(second["items"]) == 2 and len(last["items"]) == 1 and last["next_cursor"] is None
    ids = [c["id"] for p in (first, second, last) for c in p["items"]]
    assert len(set(ids)) == 5
    assert second["totals"] == first["totals"] and first["totals"]["saving_pct"] == 50.0


def test_a_bad_cursor_is_a_422(client):
    r = client.get("/api/activity", params={"session_id": "s1", "cursor": "abc"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_cursor"


def test_body_rules(client):
    for bad in (
        {"session_id": "s1", "message_id": "m1", "calls": []},
        {"session_id": "s1", "message_id": "m1", "calls": [_call()] * 101},
        {"session_id": "", "message_id": "m1", "calls": [_call()]},
        {"session_id": "s1", "message_id": "m1", "calls": [_call(input_tokens=-1)]},
        {"session_id": "s1", "message_id": "m1", "calls": [_call(cost_usd=-0.1)]},
        {"session_id": "s1", "message_id": "m1", "calls": [_call(id="not-a-uuid")]},
        {"session_id": "s1", "message_id": "m1", "calls": [_call(extra="x")]},
    ):
        assert client.post("/api/activity", json=bad).status_code == 422, bad


def test_activity_needs_sign_in(anon_client):
    assert anon_client.get("/api/activity", params={"session_id": "s1"}).status_code == 401
    assert anon_client.post("/api/activity", json={}).status_code == 401


def test_demo_reset_clears_the_records(client):
    _clean(client)
    _post(client, [_call()])
    assert client.post("/api/admin/demo-reset").status_code == 204
    assert client.get("/api/activity", params={"session_id": "s1"}).json()["totals"]["calls"] == 0
