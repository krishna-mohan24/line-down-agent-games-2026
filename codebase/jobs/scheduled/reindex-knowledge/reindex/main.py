"""Reindex job: embed every knowledge chunk whose embedding is missing or stale, then exit.

Exit code 0 = success, 1 = failure (Cloud Run marks the task failed and retries it up to max_retries).
Safe to run twice: chunks already embedded with their current content are skipped.

Environment:
  ARTICLE_IDS            optional comma-separated UUIDs; limits the run to those articles
                         (set by POST /api/jobs/reindex)
  CLOUD_RUN_TASK_INDEX   set by Cloud Run when the job runs with several parallel tasks
  CLOUD_RUN_TASK_COUNT   〃
  DB_*, GOOGLE_CLOUD_*, EMBEDDING_*   see ag_common.settings
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
import uuid

from ag_common.db import create_engine, create_session_factory
from ag_common.embeddings import create_embedder
from ag_common.indexing import embed_pending_chunks
from ag_common.logs import setup_logging
from ag_common.settings import DbSettings, GcpSettings

log = logging.getLogger("reindex")


def parse_article_ids(raw: str | None) -> list[uuid.UUID] | None:
    if not raw or not raw.strip():
        return None
    return [uuid.UUID(part.strip()) for part in raw.split(",") if part.strip()]


async def run() -> int:
    task_index = int(os.getenv("CLOUD_RUN_TASK_INDEX", "0"))
    task_count = int(os.getenv("CLOUD_RUN_TASK_COUNT", "1"))
    article_ids = parse_article_ids(os.getenv("ARTICLE_IDS"))
    engine = create_engine(DbSettings())
    try:
        async with create_session_factory(engine)() as session:
            return await embed_pending_chunks(
                session,
                create_embedder(GcpSettings()),
                article_ids=article_ids,
                task_index=task_index,
                task_count=task_count,
            )
    finally:
        await engine.dispose()


def main() -> None:
    setup_logging()
    started = time.perf_counter()
    try:
        count = asyncio.run(run())
    except Exception:
        log.exception("reindex failed")
        sys.exit(1)
    log.info("reindex complete", extra={"embedded": count, "duration_s": round(time.perf_counter() - started, 1)})


if __name__ == "__main__":
    main()
