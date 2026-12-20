"""Shared-password access gate. No database needed: protected routes are rejected before they touch it."""

import pytest

from app.core.auth import COOKIE_NAME, check_password, mint_token, token_from_headers, verify_token
from tests.conftest import TEST_PASSWORD

# The same vector is asserted in codebase/agents/tests/test_auth.py: both copies of auth.py must agree.
VECTOR_PASSWORD = "correct horse battery"
VECTOR_NOW = 1_700_000_000
VECTOR_TOKEN = "v1.1700003600.I4HONpxmrnOqn3buNFhxpfmW-hJYXkBiBzyXJkWdWiQ"


def test_token_vector_matches_the_agents_copy():
    assert mint_token(VECTOR_PASSWORD, 3600, now=VECTOR_NOW) == VECTOR_TOKEN
    assert verify_token(VECTOR_PASSWORD, VECTOR_TOKEN, now=VECTOR_NOW + 3599)


@pytest.mark.parametrize(
    "password, token, now",
    [
        (VECTOR_PASSWORD, VECTOR_TOKEN, VECTOR_NOW + 3600),  # expired
        ("another password", VECTOR_TOKEN, VECTOR_NOW),  # signed with a different password
        (VECTOR_PASSWORD, VECTOR_TOKEN.replace("1700003600", "1900003600"), VECTOR_NOW),  # expiry tampered
        (VECTOR_PASSWORD, VECTOR_TOKEN[:-2] + "AA", VECTOR_NOW),  # signature tampered
        (VECTOR_PASSWORD, "garbage", VECTOR_NOW),
        (VECTOR_PASSWORD, "", VECTOR_NOW),
        (VECTOR_PASSWORD, None, VECTOR_NOW),
        ("", VECTOR_TOKEN, VECTOR_NOW),  # no password configured
    ],
)
def test_bad_tokens_are_rejected(password, token, now):
    assert not verify_token(password, token, now=now)


def test_check_password():
    assert check_password("s3cret-value", "s3cret-value")
    assert not check_password("s3cret-value", "s3cret-valuE")
    assert not check_password("", "")


def test_token_from_headers_prefers_cookie_then_bearer():
    cookie = [(b"cookie", f"other=1; {COOKIE_NAME}=abc".encode())]
    assert token_from_headers(cookie) == "abc"
    assert token_from_headers([(b"authorization", b"Bearer xyz")]) == "xyz"
    assert token_from_headers([(b"authorization", b"Basic xyz")]) is None
    assert token_from_headers([]) is None


@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "/api/knowledge/articles"),
        ("POST", "/api/knowledge/articles"),
        ("POST", "/api/feedback"),
        ("POST", "/api/jobs/reindex"),
        ("GET", "/api/docs"),
        ("GET", "/api/openapi.json"),
        ("GET", "/api/does-not-exist"),
    ],
)
def test_protected_routes_need_sign_in(anon_client, method, path):
    r = anon_client.request(method, path, json={})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthenticated"


def test_bearer_token_is_accepted(anon_client):
    token = mint_token(TEST_PASSWORD, 60)
    r = anon_client.get("/api/openapi.json", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200


def test_login_flow(anon_client):
    assert anon_client.get("/api/auth/session").json() == {"authenticated": False}

    wrong = anon_client.post("/api/auth/login", json={"password": "nope"})
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "invalid_password"
    assert COOKIE_NAME not in anon_client.cookies

    ok = anon_client.post("/api/auth/login", json={"password": TEST_PASSWORD})
    assert ok.status_code == 204
    set_cookie = ok.headers["set-cookie"].lower()
    for flag in ("httponly", "samesite=strict", "path=/", "max-age=604800"):
        assert flag in set_cookie
    assert anon_client.get("/api/auth/session").json() == {"authenticated": True}
    assert anon_client.get("/api/openapi.json").status_code == 200

    assert anon_client.post("/api/auth/logout").status_code == 204
    assert anon_client.get("/api/auth/session").json() == {"authenticated": False}
    assert anon_client.get("/api/openapi.json").status_code == 401


def test_cookie_is_secure_by_default():
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    with TestClient(create_app(Settings(auth_cookie_secure=True))) as c:
        r = c.post("/api/auth/login", json={"password": TEST_PASSWORD})
        assert "secure" in r.headers["set-cookie"].lower()


def test_fails_closed_without_a_password():
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    with TestClient(create_app(Settings(app_password=""))) as c:
        assert c.get("/api/knowledge/articles").status_code == 503
        assert c.post("/api/auth/login", json={"password": "anything"}).status_code == 503
        assert c.get("/api/auth/session").json() == {"authenticated": False}


def test_websockets_are_gated_too():
    """No WebSocket routes ship today; one a team adds later must not bypass the gate."""
    from fastapi import WebSocket
    from fastapi.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect

    from app.core.config import Settings
    from app.main import create_app

    app = create_app(Settings())

    @app.websocket("/api/ws-probe")
    async def probe(ws: WebSocket) -> None:
        await ws.accept()
        await ws.send_text("ok")
        await ws.close()

    with TestClient(app) as c:
        with pytest.raises(WebSocketDisconnect) as closed:
            with c.websocket_connect("/api/ws-probe"):
                pass
        assert closed.value.code == 1008
        token = mint_token(TEST_PASSWORD, 60)
        with c.websocket_connect("/api/ws-probe", headers={"Authorization": f"Bearer {token}"}) as ws:
            assert ws.receive_text() == "ok"
