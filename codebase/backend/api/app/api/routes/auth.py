"""Sign-in with the shared password: POST /api/auth/login, POST /api/auth/logout, GET /api/auth/session.

These three paths are public (see PUBLIC_PATHS in app/main.py); every other route is behind AuthGate.
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, Field

from app.api.deps import SettingsDep
from app.core.auth import COOKIE_NAME, check_password, mint_token, token_from_headers, verify_token
from app.core.errors import ApiError

router = APIRouter(tags=["auth"])
log = logging.getLogger(__name__)

FAILED_LOGIN_DELAY_S = 0.3  # slows scripted guessing; a person doesn't notice


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class AuthSession(BaseModel):
    authenticated: bool


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "")


@router.post("/auth/login", status_code=status.HTTP_204_NO_CONTENT)
async def login(body: LoginRequest, request: Request, settings: SettingsDep) -> Response:
    if not settings.app_password:
        raise ApiError(503, "Sign-in is not configured on the server (APP_PASSWORD).", code="auth_not_configured")
    if not check_password(settings.app_password, body.password):
        log.warning("auth_login", extra={"ok": False, "client_ip": _client_ip(request)})
        await asyncio.sleep(FAILED_LOGIN_DELAY_S)
        raise ApiError(401, "That password isn't right.", code="invalid_password")
    ttl_s = settings.auth_ttl_hours * 3600
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.set_cookie(
        COOKIE_NAME,
        mint_token(settings.app_password, ttl_s),
        max_age=ttl_s,
        path="/",  # set by /api, also needed by /agents (same origin)
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="strict",
    )
    log.info("auth_login", extra={"ok": True, "client_ip": _client_ip(request)})
    return response


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(settings: SettingsDep) -> Response:
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, secure=settings.auth_cookie_secure, samesite="strict")
    return response


@router.get("/auth/session", response_model=AuthSession)
async def session(request: Request, settings: SettingsDep) -> AuthSession:
    token = token_from_headers(request.scope["headers"])
    return AuthSession(authenticated=verify_token(settings.app_password, token))
