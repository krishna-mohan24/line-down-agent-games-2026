"""Chunking and embedding of knowledge articles: one implementation shared by the backend, job and function.

Both operations are idempotent, so a retried Pub/Sub message, a re-run job or a duplicate request never duplicates
data: chunks are keyed by (article_id, chunk_index) and a chunk is embedded only when it has no embedding or its
content changed since it was embedded.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ag_common.chunking import chunk_markdown, content_hash
from ag_common.embeddings import Embedder
from ag_common.models import KnowledgeArticle, KnowledgeChunk

log = logging.getLogger(__name__)


async def chunk_article(session: AsyncSession, article: KnowledgeArticle) -> int:
    """(Re)build an article's chunks. Unchanged chunks keep their embeddings. Returns the chunk count."""
    texts = chunk_markdown(article.body, title=article.title)
    existing = {
        c.chunk_index: c
        for c in (await session.scalars(select(KnowledgeChunk).where(KnowledgeChunk.article_id == article.id))).all()
    }
    for index, text in enumerate(texts):
        digest = content_hash(text)
        chunk = existing.get(index)
        if chunk is None:
            session.add(KnowledgeChunk(article_id=article.id, chunk_index=index, content=text, content_hash=digest))
        elif chunk.content_hash != digest:
            chunk.content = text
            chunk.content_hash = digest  # embedded_hash now differs → picked up by embed_pending_chunks
    if len(existing) > len(texts):
        await session.execute(
            delete(KnowledgeChunk).where(
                KnowledgeChunk.article_id == article.id, KnowledgeChunk.chunk_index >= len(texts)
            )
        )
    return len(texts)


def _pending_filter():
    return or_(
        KnowledgeChunk.embedding.is_(None),
        KnowledgeChunk.embedded_hash.is_(None),
        KnowledgeChunk.embedded_hash != KnowledgeChunk.content_hash,
    )


async def embed_pending_chunks(
    session: AsyncSession,
    embedder: Embedder,
    article_ids: list[uuid.UUID] | None = None,
    batch_size: int = 50,
    task_index: int = 0,
    task_count: int = 1,
) -> int:
    """Embed every chunk that is missing or stale. Commits per batch. Returns how many chunks were embedded.

    `task_index`/`task_count` split the work across parallel Cloud Run job tasks (CLOUD_RUN_TASK_INDEX/COUNT).
    A chunk belongs to task `chunk.id % task_count`, which never changes while other tasks commit their batches.
    """
    query = select(KnowledgeChunk.id).where(_pending_filter()).order_by(KnowledgeChunk.id)
    if article_ids:
        query = query.where(KnowledgeChunk.article_id.in_(article_ids))
    ids = [cid for cid in (await session.scalars(query)).all() if cid.int % task_count == task_index]

    done = 0
    for start in range(0, len(ids), batch_size):
        batch_ids = ids[start : start + batch_size]
        chunks = (await session.scalars(select(KnowledgeChunk).where(KnowledgeChunk.id.in_(batch_ids)))).all()
        vectors = await embedder.embed([c.content for c in chunks], task_type="RETRIEVAL_DOCUMENT")
        now = datetime.now(UTC)
        for chunk, vector in zip(chunks, vectors, strict=True):
            chunk.embedding = vector
            chunk.embedding_model = embedder.model
            chunk.embedded_hash = chunk.content_hash
            chunk.embedded_at = now
        await session.commit()
        done += len(chunks)
        log.info("embedded batch", extra={"count": len(chunks), "total": done, "of": len(ids)})
    return done
