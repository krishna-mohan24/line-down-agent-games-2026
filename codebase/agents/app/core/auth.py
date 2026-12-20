"""Shared-password access gate: a signed session token and a deny-by-default ASGI middleware.

The same file lives in codebase/backend/api/app/core/auth.py and codebase/agents/app/core/auth.py (the agents service
does not depend on packages/common). Keep the two copies identical; each service's tests check the same test vector.

- POST /api/auth/login (backend) checks APP_PASSWORD and sets an HttpOnly cookie holding mint_token(...).
- AuthGate (both services) lets a request through only with a valid token: the cookie (browser) or
  `Authorization: Bearer <token>` (the agents service calling the backend). Everything else gets 401.
- The signing key is derived from APP_PASSWORD, so changing the password signs everyone out.
Standard library only. Never log a password or a token.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from collections.abc import Awaitable, Callable, Iterable, MutableMapping
from typing import Any

COOKIE_NAME = "ag_session"
_VERSION = "v1"

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


def _key(password: str) -> bytes:
    return hmac.new(password.encode(), b"ag-session-key-v1", hashlib.sha256).digest()


def _sign(password: str, payload: str) -> str:
    digest = hmac.new(_key(password), payload.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def check_password(expected: str, given: str) -> bool:
    """Constant-time comparison. An empty expected password never matches."""
    return bool(expected) and hmac.compare_digest(expected.encode(), given.encode())


def mint_token(password: str, ttl_s: int, now: float | None = None) -> str:
    """A token valid for ttl_s seconds: "v1.<expiry epoch>.<HMAC-SHA256>"."""
    exp = int((time.time() if now is None else now) + ttl_s)
    payload = f"{_VERSION}.{exp}"
    return f"{payload}.{_sign(password, payload)}"


def verify_token(password: str, token: str | None, now: float | None = None) -> bool:
    """True only for an unexpired token signed with this password. Never raises."""
    if not password or not token:
        return False
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != _VERSION or not parts[1].isdigit():
        return False
    if not hmac.compare_digest(_sign(password, f"{parts[0]}.{parts[1]}"), parts[2]):
        return False
    return int(parts[1]) > (time.time() if now is None else now)


def token_from_headers(headers: Iterable[tuple[bytes, bytes]]) -> str | None:
    """The session cookie, else an `Authorization: Bearer` token, from raw ASGI headers."""
    bearer = None
    for name, value in headers:
        if name == b"cookie":
            for part in value.decode("latin-1").split(";"):
                key, _, val = part.strip().partition("=")
                if key == COOKIE_NAME and val:
                    return val
        elif name == b"authorization":
            scheme, _, credentials = value.decode("latin-1").partition(" ")
            if scheme.lower() == "bearer" and credentials.strip():
                bearer = credentials.strip()
    return bearer


class AuthGate:
    """Pure ASGI middleware (does not buffer streamed responses, so SSE keeps working).

    Lets through: the lifespan scope, CORS preflight, exact public paths, and requests with a valid token. HTTP
    gets 503 auth_not_configured when no password is set (fail closed), else 401 unauthenticated. A WebSocket without
    a valid token is closed with 1008 (policy violation) before the app sees it.
    """

    def __init__(self, app: ASGIApp, *, password: str, public_paths: Iterable[str]) -> None:
        self.app = app
        self.password = password
        self.public_paths = frozenset(public_paths)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            if verify_token(self.password, token_from_headers(scope["headers"])):
                await self.app(scope, receive, send)
            else:
                await send({"type": "websocket.close", "code": 1008})
            return
        if scope["method"] == "OPTIONS" or scope["path"] in self.public_paths:
            await self.app(scope, receive, send)
            return
        if not self.password:
            await _error(send, 503, "auth_not_configured", "Sign-in is not configured on the server (APP_PASSWORD).")
            return
        if verify_token(self.password, token_from_headers(scope["headers"])):
            await self.app(scope, receive, send)
            return
        await _error(send, 401, "unauthenticated", "Sign in required.")


async def _error(send: Send, status: int, code: str, message: str) -> None:
    body = json.dumps({"error": {"code": code, "message": message, "retryable": False}}).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    if status == 401:
        headers.append((b"www-authenticate", b'Bearer realm="app"'))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})
