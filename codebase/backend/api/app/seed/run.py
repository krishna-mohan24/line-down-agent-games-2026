"""Seed the knowledge base from app/seed/articles/*.md (built-in help articles; no client data, ADR 018).
Run by `python -m app.migrate`.

Idempotent: upsert by slug, re-chunk on change, one transaction for the whole seed.

Each file starts with a small front matter block:

    ---
    title: How judging works
    source_url: JUDGING.md
    tags: judging, rubric
    ---

The slug is the file name. Replace these files (or this module) with your own data.
"""

from __future__ import annotations

from pathlib import Path

from ag_common.db import create_engine, create_session_factory
from ag_common.indexing import chunk_article
from ag_common.models import KnowledgeArticle
from ag_common.settings import DbSettings
from sqlalchemy import select

ARTICLES_DIR = Path(__file__).resolve().parent / "articles"


def parse_article(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    meta: dict[str, str] = {}
    body = text
    if text.startswith("---"):
        _, header, body = text.split("---", 2)
        for line in header.strip().splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    return {
        "slug": path.stem,
        "title": meta.get("title", path.stem.replace("-", " ").capitalize()),
        "source_url": meta.get("source_url") or None,
        "tags": [t.strip() for t in meta.get("tags", "").split(",") if t.strip()],
        "body": body.strip(),
    }


async def seed(settings: DbSettings | None = None) -> tuple[int, int]:
    engine = create_engine(settings or DbSettings())
    created = updated = 0
    try:
        async with create_session_factory(engine)() as session:
            for path in sorted(ARTICLES_DIR.glob("*.md")):
                data = parse_article(path)
                article = await session.scalar(select(KnowledgeArticle).where(KnowledgeArticle.slug == data["slug"]))
                if article is None:
                    article = KnowledgeArticle(**data)
                    session.add(article)
                    created += 1
                elif any(getattr(article, k) != v for k, v in data.items()):
                    for k, v in data.items():
                        setattr(article, k, v)
                    updated += 1
                else:
                    continue
                await session.flush()
                await chunk_article(session, article)
            await session.commit()
    finally:
        await engine.dispose()
    return created, updated
