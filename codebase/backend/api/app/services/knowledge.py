"""Knowledge base operations: list, get, create (chunk + publish event) and semantic search with pgvector."""

from __future__ import annotations

import logging
import re
import uuid

from ag_common.embeddings import Embedder
from ag_common.events import ArticleEvent
from ag_common.indexing import chunk_article
from ag_common.models import KnowledgeArticle, KnowledgeChunk
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.schemas.knowledge import Article, ArticleCreate, ArticleSummary, SearchResponse, SearchResult
from app.services.events import EventPublisher

log = logging.getLogger(__name__)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:120] or uuid.uuid4().hex[:12]


def _counts():
    return (
        select(
            KnowledgeChunk.article_id,
            func.count(KnowledgeChunk.id).label("chunk_count"),
            func.count(KnowledgeChunk.embedding).label("embedded_count"),
        )
        .group_by(KnowledgeChunk.article_id)
        .subquery()
    )


def _with_counts(article: KnowledgeArticle, chunk_count: int | None, embedded_count: int | None) -> dict:
    data = {c: getattr(article, c) for c in ("id", "slug", "title", "source_url", "tags", "updated_at", "created_at")}
    data["body"] = article.body
    data["chunk_count"] = chunk_count or 0
    data["embedded_count"] = embedded_count or 0
    return data


async def list_articles(session: AsyncSession, q: str | None, limit: int) -> list[ArticleSummary]:
    counts = _counts()
    stmt = (
        select(KnowledgeArticle, counts.c.chunk_count, counts.c.embedded_count)
        .outerjoin(counts, counts.c.article_id == KnowledgeArticle.id)
        .order_by(KnowledgeArticle.title)
        .limit(limit)
    )
    if q:
        stmt = stmt.where(KnowledgeArticle.title.icontains(q, autoescape=True))
    rows = (await session.execute(stmt)).all()
    return [ArticleSummary.model_validate(_with_counts(a, cc, ec)) for a, cc, ec in rows]


async def get_article(session: AsyncSession, id_or_slug: str) -> Article:
    counts = _counts()
    stmt = select(KnowledgeArticle, counts.c.chunk_count, counts.c.embedded_count).outerjoin(
        counts, counts.c.article_id == KnowledgeArticle.id
    )
    try:
        stmt = stmt.where(KnowledgeArticle.id == uuid.UUID(id_or_slug))
    except ValueError:
        stmt = stmt.where(KnowledgeArticle.slug == id_or_slug)
    row = (await session.execute(stmt)).first()
    if row is None:
        raise ApiError(404, f"Article '{id_or_slug}' not found")
    return Article.model_validate(_with_counts(*row))


async def create_article(session: AsyncSession, publisher: EventPublisher, data: ArticleCreate) -> Article:
    slug = data.slug or slugify(data.title)
    article = KnowledgeArticle(slug=slug, title=data.title, body=data.body, source_url=data.source_url, tags=data.tags)
    session.add(article)
    try:
        await session.flush()  # the unique slug constraint decides, so two concurrent requests can't both win
    except IntegrityError:
        await session.rollback()
        raise ApiError(409, f"An article with slug '{slug}' already exists") from None
    await chunk_article(session, article)
    await session.commit()
    # Embedding happens asynchronously in the embed-article function (Pub/Sub), not in this request.
    # The article is already saved, so a failed publish is logged, not returned as an error: the reindex job
    # (nightly, or POST /api/jobs/reindex) embeds anything the event did not.
    try:
        await publisher.publish(ArticleEvent(article_id=article.id))
    except Exception:
        log.warning("could not publish article event; the reindex job will embed it", exc_info=True)
    return await get_article(session, str(article.id))


async def search(session: AsyncSession, embedder: Embedder, query: str, top_k: int, min_score: float) -> SearchResponse:
    [vector] = await embedder.embed([query], task_type="RETRIEVAL_QUERY")
    distance = KnowledgeChunk.embedding.cosine_distance(vector)
    stmt = (
        select(KnowledgeChunk, KnowledgeArticle, (1 - distance).label("score"))
        .join(KnowledgeArticle, KnowledgeArticle.id == KnowledgeChunk.article_id)
        .where(KnowledgeChunk.embedding.is_not(None))
        .order_by(distance)
        .limit(top_k)
    )
    results = [
        SearchResult(
            chunk_id=chunk.id,
            article_id=article.id,
            slug=article.slug,
            title=article.title,
            source_url=article.source_url,
            content=chunk.content,
            score=round(float(score), 4),
        )
        for chunk, article, score in (await session.execute(stmt)).all()
        if score >= min_score
    ]
    # An empty list is the "not found" signal the agent relies on: it must never pad with weak matches.
    return SearchResponse(query=query, results=results)
