"""FastAPI dependencies: one DB session per request, and the shared clients created at startup."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from ag_common.embeddings import Embedder
from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.services.events import EventPublisher
from app.services.storage import Storage


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    # Closing the session rolls back anything not committed, so a failed request never leaves a half-written row.
    async with request.app.state.session_factory() as session:
        yield session


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_embedder(request: Request) -> Embedder:
    return request.app.state.embedder


def get_publisher(request: Request) -> EventPublisher:
    return request.app.state.publisher


def get_storage(request: Request) -> Storage:
    return request.app.state.storage


SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
EmbedderDep = Annotated[Embedder, Depends(get_embedder)]
PublisherDep = Annotated[EventPublisher, Depends(get_publisher)]
StorageDep = Annotated[Storage, Depends(get_storage)]
