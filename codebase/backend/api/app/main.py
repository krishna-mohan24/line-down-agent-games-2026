"""FastAPI application: every route lives under /api so the load balancer can route /api/* here without rewrites."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from ag_common.db import create_engine, create_session_factory
from ag_common.embeddings import create_embedder
from ag_common.logs import setup_logging
from fastapi import FastAPI

from app.api.routes import (
    activity,
    admin,
    auth,
    contracts,
    documents,
    entities,
    erp,
    feedback,
    graph,
    health,
    ingest,
    jobs,
    knowledge,
    notices,
    proposals,
)
from app.core.auth import AuthGate
from app.core.config import Settings
from app.core.errors import install_error_handlers
from app.services.events import create_publisher
from app.services.storage import create_storage

PUBLIC_PATHS = ("/api/health", "/api/auth/login", "/api/auth/logout", "/api/auth/session")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    setup_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings)
        app.state.settings = settings
        app.state.session_factory = create_session_factory(engine)
        app.state.embedder = create_embedder(settings)
        app.state.publisher = create_publisher(settings)
        app.state.storage = create_storage(settings)
        try:
            yield
        finally:
            await app.state.publisher.close()
            await engine.dispose()

    app = FastAPI(
        title="Agent Games API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    install_error_handlers(app)
    routers = (health.router, auth.router, knowledge.router, feedback.router, jobs.router, admin.router, graph.router,
               entities.router, erp.router, documents.router, ingest.router, contracts.router, notices.router,
               proposals.router, activity.router)
    for router in routers:
        app.include_router(router, prefix="/api")
    # Deny by default: every route except these needs the session cookie or a Bearer token (app/core/auth.py).
    app.add_middleware(AuthGate, password=settings.app_password, public_paths=PUBLIC_PATHS)
    return app


app = create_app()
