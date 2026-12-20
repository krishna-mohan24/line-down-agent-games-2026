"""Shared-password access gate on the agents service, and the Bearer token it sends to the backend."""

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from google.adk.sessions import InMemorySessionService

from app.clients.backend import BackendClient
from app.core.auth import COOKIE_NAME, mint_token, verify_token
from app.core.config import Settings
from app.main import create_app
from tests.conftest import TEST_PASSWORD

# The same vector is asserted in codebase/backend/api/tests/test_auth.py: both copies of auth.py must agree.
VECTOR_PASSWORD = "correct horse battery"
VECTOR_NOW = 1_700_000_000
VECTOR_TOKEN = "v1.1700003600.I4HONpxmrnOqn3buNFhxpfmW-hJYXkBiBzyXJkWdWiQ"


def test_token_vector_matches_the_backend_copy():
    assert mint_token(VECTOR_PASSWORD, 3600, now=VECTOR_NOW) == VECTOR_TOKEN
    assert verify_token(VECTOR_PASSWORD, VECTOR_TOKEN, now=VECTOR_NOW + 3599)
    assert not verify_token(VECTOR_PASSWORD, VECTOR_TOKEN, now=VECTOR_NOW + 3600)


@pytest.fixture
def anon():
    app = create_app(Settings(SESSION_DB_URL="sqlite+aiosqlite:///:memory:"), session_service=InMemorySessionService())
    with TestClient(app) as c:
        yield c


def test_health_is_public(anon):
    assert anon.get("/agents/health").status_code == 200


@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "/agents/agents"),
        ("GET", "/agents/sessions?user_id=u"),
        ("DELETE", "/agents/sessions/s1?user_id=u"),
        ("POST", "/agents/chat/stream"),
        ("GET", "/agents/docs"),
        ("GET", "/agents/openapi.json"),
    ],
)
def test_protected_routes_need_sign_in(anon, method, path):
    r = anon.request(method, path, json={"user_id": "u", "message": "hi"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthenticated"


def test_cookie_or_bearer_is_accepted(anon):
    token = mint_token(TEST_PASSWORD, 60)
    assert anon.get("/agents/agents", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    anon.cookies.set(COOKIE_NAME, token)
    assert anon.get("/agents/agents").status_code == 200


def test_token_signed_with_another_password_is_rejected(anon):
    anon.cookies.set(COOKIE_NAME, mint_token("some-other-password", 60))
    assert anon.get("/agents/agents").status_code == 401


def test_fails_closed_without_a_password():
    settings = Settings(SESSION_DB_URL="sqlite+aiosqlite:///:memory:", APP_PASSWORD="")
    with TestClient(create_app(settings, session_service=InMemorySessionService())) as c:
        assert c.get("/agents/agents").status_code == 503
        assert c.get("/agents/health").status_code == 200


async def test_backend_client_sends_a_valid_bearer_token():
    with respx.mock(base_url="http://backend.test") as router:
        route = router.get("/api/knowledge/articles/x").mock(
            return_value=httpx.Response(200, json={"id": "1", "slug": "x", "title": "X", "body": ""})
        )
        client = BackendClient("http://backend.test", password=TEST_PASSWORD)
        try:
            await client._request("GET", "/api/knowledge/articles/x")
        finally:
            await client.aclose()
    auth = route.calls.last.request.headers["authorization"]
    assert auth.startswith("Bearer ") and verify_token(TEST_PASSWORD, auth.removeprefix("Bearer "))
