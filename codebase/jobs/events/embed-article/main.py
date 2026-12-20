"""embed-article: a Cloud Run function that receives Pub/Sub push messages.

A `knowledge.article.created` event → embed that article's chunks inline (seconds of work).
A `bulk` event → start the reindex Cloud Run job instead (long work must not run inside a request).
This is also the pattern for "Pub/Sub starts a Cloud Run job": Pub/Sub can't run a job itself.

Delivery is at-least-once, so handling is idempotent (chunks embedded with unchanged content are skipped).
Responses: 2xx = ack. 5xx = Pub/Sub retries with backoff; after 5 attempts the message goes to the dead-letter topic.
A malformed message is acked (204) and logged: retrying it would never succeed.
"""

from __future__ import annotations

import asyncio
import logging
import os

import functions_framework
from ag_common.db import create_engine, create_session_factory
from ag_common.embeddings import create_embedder
from ag_common.events import ArticleEvent, InvalidEnvelope, parse_push_envelope
from ag_common.indexing import embed_pending_chunks
from ag_common.jobs import run_job
from ag_common.logs import setup_logging
from ag_common.settings import DbSettings, GcpSettings

setup_logging()
log = logging.getLogger("embed-article")


async def embed_article(event: ArticleEvent) -> int:
    # A new engine per message: asyncio.run() gives each request its own event loop, and connections can't be shared
    # across loops.
    engine = create_engine(DbSettings())
    try:
        async with create_session_factory(engine)() as session:
            return await embed_pending_chunks(session, create_embedder(), article_ids=[event.article_id])
    finally:
        await engine.dispose()


async def start_reindex_job() -> str | None:
    project = GcpSettings().google_cloud_project
    region = os.getenv("REGION", "us-central1")
    return await run_job(project, region, os.getenv("REINDEX_JOB_NAME", "ag-reindex-knowledge"))


def process(body: object) -> tuple[str, int]:
    """Handle one push body. Returns (response text, HTTP status). Separate from the HTTP layer for testing."""
    try:
        message_id, event = parse_push_envelope(body)
    except InvalidEnvelope as exc:
        log.error("dropping malformed message", extra={"error": str(exc)})
        return "malformed message acknowledged", 204

    fields = {"message_id": message_id, "event_type": event.type, "article_id": str(event.article_id)}
    try:
        if event.bulk:
            execution = asyncio.run(start_reindex_job())
            log.info("bulk event: reindex job started", extra={**fields, "execution": execution})
            return "reindex started", 200
        count = asyncio.run(embed_article(event))
        log.info("article embedded", extra={**fields, "embedded": count})
        return f"embedded {count} chunks", 200
    except Exception:
        log.exception("event handling failed; Pub/Sub will retry", extra=fields)
        return "retry", 500


@functions_framework.http
def handle(request):  # Flask request, provided by functions-framework
    return process(request.get_json(silent=True))
