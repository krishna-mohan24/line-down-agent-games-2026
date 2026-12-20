"""Schemas for health, feedback and jobs."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    database: str
    vector: str


class FeedbackCreate(BaseModel):
    session_id: str = Field(min_length=1, max_length=200)
    message_id: str = Field(min_length=1, max_length=200)
    user_id: str = Field(min_length=1, max_length=200)
    rating: Literal[1, -1]
    comment: str | None = Field(default=None, max_length=2000)


class Created(BaseModel):
    id: uuid.UUID


class ReindexRequest(BaseModel):
    article_ids: list[uuid.UUID] | None = Field(default=None, max_length=500)


class ReindexResponse(BaseModel):
    mode: Literal["cloudrun", "local"]
    execution: str | None = None
    message: str
