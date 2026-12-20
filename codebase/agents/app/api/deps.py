"""Shared API plumbing: the services built once at startup, and the contract's error body."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from fastapi.responses import JSONResponse
from google import genai
from google.adk.runners import Runner
from google.adk.sessions import BaseSessionService

from app.core.config import Settings


@dataclass
class Services:
    settings: Settings
    session_service: BaseSessionService
    runners: dict[str, Runner]  # agent_id → Runner
    genai_client: genai.Client | None  # light-model calls; None = template thoughts and no suggestion


def get_services(request: Request) -> Services:
    return request.app.state.services


ServicesDep = Annotated[Services, Depends(get_services)]


def error_response(status: int, code: str, message: str, retryable: bool = False) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "retryable": retryable}}
    return JSONResponse(status_code=status, content=body)
