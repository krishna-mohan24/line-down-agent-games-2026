"""Must-have smoke test of BL-001's golden path g01, end to end through the chat endpoint against the real model.

Real: the chat endpoint, the ADK runner, the Blast Radius agent, Gemini on Vertex AI (ADC), the skill and the tool.
Faked: the backend's POST /api/graph/exposure (the g01 state: no confirmed path, Brightline and Corvan unmapped).
Skipped when Application Default Credentials (with a project) aren't available, e.g. in CI and the test container.
Set SMOKE_GOOGLE_CLOUD_PROJECT to pick the Vertex AI project; otherwise the one ADC resolves is used.
"""

import json
import os

import pytest
from fastapi.testclient import TestClient
from google.adk.sessions import InMemorySessionService

from app.clients import backend
from app.core.auth import COOKIE_NAME, mint_token
from app.core.config import Settings
from app.main import create_app
from tests.conftest import TEST_PASSWORD

G01 = {
    "site": {"query": "NorthRiver", "id": None, "name": None},
    "vehicle": {"id": "v-t1", "name": "T1 pickup"},
    "verdict": "cannot_rule_out",
    "paths": [],
    "unknowns": [
        {"id": "c-bright", "name": "Brightline Stamping", "reason": "no upstream records"},
        {"id": "c-corvan", "name": "Corvan Castings", "reason": "no upstream records"},
    ],
    "checked_vehicles": [{"id": "v-t1", "name": "T1 pickup", "verdict": "cannot_rule_out"}],
}


def _adc_project() -> str | None:
    """The real project: SMOKE_GOOGLE_CLOUD_PROJECT, else the one ADC resolves (conftest's placeholder hidden)."""
    if os.environ.get("SMOKE_GOOGLE_CLOUD_PROJECT"):
        return os.environ["SMOKE_GOOGLE_CLOUD_PROJECT"]
    placeholder = os.environ.pop("GOOGLE_CLOUD_PROJECT", None)
    try:
        import google.auth

        _, project = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        return project
    except Exception:
        return None
    finally:
        if placeholder is not None:
            os.environ["GOOGLE_CLOUD_PROJECT"] = placeholder


PROJECT = _adc_project()
pytestmark = pytest.mark.skipif(not PROJECT, reason="no Application Default Credentials with a project")


class FakeBackend:
    def __init__(self):
        self.calls = []

    async def trace_exposure(self, site, vehicle=None, max_depth=6):
        self.calls.append({"site": site, "vehicle": vehicle})
        return backend.ExposureResult.model_validate(G01)

    async def aclose(self):
        pass


def _events(text: str) -> list[tuple[str, dict]]:
    out = []
    for frame in text.split("\n\n"):
        lines = [line for line in frame.split("\n") if line and not line.startswith(":")]
        if lines:
            name = next(line[7:] for line in lines if line.startswith("event: "))
            out.append((name, json.loads(next(line[6:] for line in lines if line.startswith("data: ")))))
    return out


def test_g01_cannot_rule_out_names_the_unmapped_suppliers(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", PROJECT)
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "true")
    fake = FakeBackend()
    monkeypatch.setattr(backend, "_client", fake)
    settings = Settings(GOOGLE_CLOUD_PROJECT=PROJECT, SESSION_DB_URL="sqlite+aiosqlite:///:memory:")
    with TestClient(create_app(settings, session_service=InMemorySessionService())) as client:
        client.cookies.set(COOKIE_NAME, mint_token(TEST_PASSWORD, 3600))
        client.app.state.services.genai_client = None  # template thoughts, no suggestion: only the agent's calls
        response = client.post(
            "/agents/chat/stream", json={"user_id": "smoke", "message": "Does the NorthRiver fire affect our pickup?"}
        )
    events = _events(response.text)
    names = [n for n, _ in events]
    assert names[-1] == "done", events[-1]

    steps = {d["name"]: d for n, d in events if n == "step" and d["status"] == "done"}
    assert "load_skill" in steps and "graph_trace_exposure" in steps
    assert "northriver" in fake.calls[0]["site"].lower()

    cards = [d for n, d in events if n == "card"]
    assert cards and cards[0]["kind"] == "exposure" and cards[0]["data"] == G01

    answer = "".join(d["delta"] for n, d in events if n == "text").lower()
    assert "rule" in answer and "out" in answer, answer  # "can't rule it out"
    assert "brightline" in answer and "corvan" in answer, answer
    assert "not exposed" not in answer, answer
