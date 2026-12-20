"""Request and response models: the OpenAPI document at /api/docs is generated from these."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ArticleCreate(BaseModel):
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=120)
    title: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=200_000)
    source_url: str | None = Field(default=None, max_length=1000)
    tags: list[str] = Field(default_factory=list, max_length=20)


class ArticleSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    title: str
    source_url: str | None
    tags: list[str]
    chunk_count: int = 0
    embedded_count: int = 0
    updated_at: datetime


class Article(ArticleSummary):
    body: str
    created_at: datetime


class ArticleList(BaseModel):
    items: list[ArticleSummary]


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=5, ge=1, le=10)
    min_score: float | None = Field(default=None, ge=0, le=1)


class SearchResult(BaseModel):
    chunk_id: uuid.UUID
    article_id: uuid.UUID
    slug: str
    title: str
    source_url: str | None
    content: str
    score: float


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]
