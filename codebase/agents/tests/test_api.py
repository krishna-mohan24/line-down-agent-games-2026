import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from google.adk.sessions import InMemorySessionService

from app import registry
from app.core.auth import COOKIE_NAME, mint_token
from app.core.config import Settings
from app.main import create_app
from tests.conftest import TEST_PASSWORD
from tests.fakes import FIXTURE_ID, FIXTURE_SPEC, SEARCH_RESPONSE, fixture_script


class FakeRunner:
    """Stands in for ADK's Runner: replays a scripted fixture-agent run, no model calls."""

    def __init__(self):
        self.calls = []

    async def run_async(self, *, user_id, session_id, new_message=None, state_delta=None, run_config=None):
        self.calls.append(
            {
                "user_id": user_id,
                "session_id": session_id,
                "state_delta": state_delta,
                "max_llm_calls": run_config.max_llm_calls,
            }
        )
        for event in fixture_script():
            await asyncio.sleep(0.05)  # like a real model: gives the narrator time to release a thought
            yield event


@pytest.fixture
def client(monkeypatch):
    registry.get_registry()  # the real agents, then the test-only fixture agent next to them
    monkeypatch.setitem(registry._REGISTRY, FIXTURE_ID, FIXTURE_SPEC)
    settings = Settings(SESSION_DB_URL="sqlite+aiosqlite:///:memory:", HEARTBEAT_S=5.0)
    app = create_app(settings, session_service=InMemorySessionService())
    with TestClient(app) as c:
        c.cookies.set(COOKIE_NAME, mint_token(TEST_PASSWORD, 3600))  # signed in, as the browser would be
        c.fake_runner = FakeRunner()
        app.state.services.runners[FIXTURE_ID] = c.fake_runner
        app.state.services.genai_client = None  # no Vertex AI: template thoughts, no suggestion
        yield c


def parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    for frame in text.split("\n\n"):
        lines = [line for line in frame.split("\n") if line and not line.startswith(":")]
        if not lines:
            continue
        name = next(line[7:] for line in lines if line.startswith("event: "))
        data = json.loads(next(line[6:] for line in lines if line.startswith("data: ")))
        events.append((name, data))
    return events


def test_health(client):
    response = client.get("/agents/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "sessions": "ok"}


def test_catalog(client):
    items = client.get("/agents/agents").json()["items"]
    assert [i["id"] for i in items] == ["blast_radius", FIXTURE_ID]
    card = items[0]
    assert card["name"] == "Line Down" and card["model"] == "gemini-3.5-flash"
    assert card["starter_prompts"] and all(p["prompt"] for p in card["starter_prompts"])
    assert [t["name"] for t in card["tools"]] == [
        "load_skill",
        "graph_trace_exposure",
        "doc_extract_links",
        "erp_runway",
        "contract_obligations",
        "notice_draft",
    ]


def test_openapi_is_under_prefix(client):
    assert client.get("/agents/openapi.json").status_code == 200


def test_validation_errors_use_contract_shape(client):
    response = client.post("/agents/chat/stream", json={"user_id": "u", "message": ""})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    response = client.post("/agents/chat/stream", json={"user_id": "u", "message": "x" * 4001})
    assert response.status_code == 422
    too_many = client.post("/agents/chat/stream", json={"user_id": "u", "message": "hi", "document_ids": ["d"] * 6})
    assert too_many.status_code == 422
    unknown = client.post("/agents/chat/stream", json={"agent_id": "nope", "user_id": "u", "message": "hi"})
    assert unknown.status_code == 404 and unknown.json()["error"]["code"] == "unknown_agent"


def test_chat_stream_end_to_end_and_session_rebuild(client):
    response = client.post(
        "/agents/chat/stream",
        json={"agent_id": FIXTURE_ID, "user_id": "u1", "message": "How is Agentic UX scored?", "document_ids": ["d1"]},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-accel-buffering"] == "no"
    events = parse_sse(response.text)
    names = [n for n, _ in events]

    assert names[0] == "session"
    assert names[-1] == "done"
    assert "error" not in names
    session_id = events[0][1]["session_id"]
    assert events[0][1]["title"] == "How is Agentic UX scored?"

    first_text = names.index("text")
    assert "thought" in names[:first_text]
    assert "thought" not in names[first_text:]
    assert "".join(d["delta"] for n, d in events if n == "text") == "Agentic UX is scored on trust features [1]."
    assert [d for n, d in events if n == "card"] == [{"id": "c1", "kind": "exposure", "data": SEARCH_RESPONSE}]
    sources = next(d for n, d in events if n == "sources")
    assert [s["slug"] for s in sources["items"]] == ["agentic-ux"]
    done = events[-1][1]
    assert done["usage"]["llm_calls"] == 3 and done["model"] == "gemini-3.5-flash"
    assert client.fake_runner.calls[0]["state_delta"]["question"] == "How is Agentic UX scored?"
    assert client.fake_runner.calls[0]["state_delta"]["document_ids"] == ["d1"]
    assert client.fake_runner.calls[0]["max_llm_calls"] == 12

    params = {"user_id": "u1", "agent_id": FIXTURE_ID}
    listed = client.get("/agents/sessions", params=params).json()["items"]
    assert [(s["id"], s["title"]) for s in listed] == [(session_id, "How is Agentic UX scored?")]

    detail = client.get(f"/agents/sessions/{session_id}", params=params).json()
    roles = [m["role"] for m in detail["messages"]]
    assert roles == ["user", "assistant"]
    assistant = detail["messages"][1]
    assert assistant["id"] == done["message_id"]
    assert assistant["text"].endswith("[1].")
    assert [s["slug"] for s in assistant["sources"]] == ["agentic-ux"]
    assert any(s["name"] == "search_knowledge" and s["status"] == "done" for s in assistant["steps"])
    assert assistant["cards"] == [{"id": "c1", "kind": "exposure", "data": SEARCH_RESPONSE}]

    other = {"user_id": "someone-else", "agent_id": FIXTURE_ID}
    assert client.get(f"/agents/sessions/{session_id}", params=other).status_code == 404
    assert client.delete(f"/agents/sessions/{session_id}", params=params).status_code == 204
    assert client.get(f"/agents/sessions/{session_id}", params=params).status_code == 404


class EmptyRunner:
    async def run_async(self, **kwargs):
        return
        yield  # pragma: no cover


def test_a_turn_with_no_text_and_no_card_says_so_instead_of_staying_blank(client):
    client.app.state.services.runners[FIXTURE_ID] = EmptyRunner()
    body = {"agent_id": FIXTURE_ID, "user_id": "u", "message": "hi"}
    events = parse_sse(client.post("/agents/chat/stream", json=body).text)
    text = "".join(d["delta"] for n, d in events if n == "text")
    assert text.startswith("I couldn't put an answer together") and events[-1][0] == "done"
    session_id = events[0][1]["session_id"]
    detail = client.get(f"/agents/sessions/{session_id}", params={"user_id": "u", "agent_id": FIXTURE_ID}).json()
    assert detail["messages"][1]["text"] == text


def test_unknown_session_streams_error(client):
    body = {"agent_id": FIXTURE_ID, "user_id": "u", "session_id": "missing", "message": "hi"}
    response = client.post("/agents/chat/stream", json=body)
    events = parse_sse(response.text)
    assert events == [("error", {"code": "session_not_found", "message": "Session not found", "retryable": False})]


class HangingRunner:
    async def run_async(self, **kwargs):
        await asyncio.sleep(10)
        yield  # pragma: no cover


def test_agent_run_timeout_becomes_error_event(client):
    client.app.state.services.settings.REQUEST_TIMEOUT_S = 0.2
    client.app.state.services.runners[FIXTURE_ID] = HangingRunner()
    body = {"agent_id": FIXTURE_ID, "user_id": "u", "message": "hi"}
    events = parse_sse(client.post("/agents/chat/stream", json=body).text)
    assert events[0][0] == "session"
    assert events[-1] == (
        "error",
        {"code": "timeout", "message": "The agent took too long to answer.", "retryable": True},
    )


def test_health_with_database_session_service(tmp_path):
    """The real ADK DatabaseSessionService on SQLite (no Postgres needed)."""
    settings = Settings(SESSION_DB_URL=f"sqlite+aiosqlite:///{tmp_path / 'sessions.db'}")
    with TestClient(create_app(settings)) as c:
        assert c.get("/agents/health").json() == {"status": "ok", "sessions": "ok"}
