"""Agents service: FastAPI app, every route under /agents (the load balancer routes /agents/* here).

Everything expensive is built once in the lifespan (session service, one ADK Runner per registered agent, the Gen AI
client) and shared by all requests, so request handlers stay stateless.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from google.adk.apps import App
from google.adk.runners import Runner
from google.adk.sessions import BaseSessionService, DatabaseSessionService

from app.api import catalog, chat, health, sessions
from app.api.deps import Services, error_response
from app.clients.backend import close_backend_client
from app.core.auth import AuthGate
from app.core.config import Settings, get_settings
from app.core.genai import make_genai_client
from app.core.logging import configure_logging, log_event
from app.registry import get_registry

PREFIX = "/agents"
PUBLIC_PATHS = (f"{PREFIX}/health",)


def build_services(settings: Settings, session_service: BaseSessionService | None = None) -> Services:
    session_service = session_service or DatabaseSessionService(db_url=settings.session_db_url)
    # App accepts any root: an ADK Agent or a 2.x Workflow.
    runners = {
        agent_id: Runner(
            app=App(name=agent_id, root_agent=spec.build_root_agent(settings)), session_service=session_service
        )
        for agent_id, spec in get_registry().items()
    }
    try:
        genai_client = make_genai_client(settings)
    except Exception as exc:  # e.g. no project configured: degrade to template thoughts, no suggestion
        log_event("genai_client_unavailable", level=logging.WARNING, error=type(exc).__name__)
        genai_client = None
    return Services(settings=settings, session_service=session_service, runners=runners, genai_client=genai_client)


def create_app(settings: Settings | None = None, session_service: BaseSessionService | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.LOG_LEVEL, settings.LOG_FORMAT)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.ENABLE_TRACING:
            from app.core.tracing import setup_tracing

            setup_tracing(settings.GOOGLE_CLOUD_PROJECT)
        services = app.state.services = build_services(settings, session_service)
        log_event("startup", agents=sorted(services.runners), model=settings.AGENT_MODEL)
        try:
            yield
        finally:
            await close_backend_client()
            if isinstance(services.session_service, DatabaseSessionService):
                await services.session_service.close()  # dispose of the database connection pool

    app = FastAPI(
        title="Agent Games — agents service",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=f"{PREFIX}/docs",
        openapi_url=f"{PREFIX}/openapi.json",
        redoc_url=None,
    )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        """Request validation errors in the contract's error shape, naming the first bad field."""
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
        message = f"{where}: {first.get('msg', 'invalid request')}" if where else "Invalid request"
        return error_response(422, "invalid_request", message)

    for module in (health, catalog, sessions, chat):
        app.include_router(module.router, prefix=PREFIX)
    # Deny by default: every route except /agents/health needs the session cookie or a Bearer token.
    app.add_middleware(AuthGate, password=settings.APP_PASSWORD, public_paths=PUBLIC_PATHS)
    return app


app = create_app()
