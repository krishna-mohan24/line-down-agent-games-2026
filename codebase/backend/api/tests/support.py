"""Shared test helpers. The supply-chain sample comes from tests/sample_data.py (loaded through the ingest service,
ADR 018); the purchase terms come from tests/data/terms.json. Tests build their own data and clear it again: they never
read the client data, which only exists in the database after scripts/load_dataset.py."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from ag_common.db import create_engine, create_session_factory
from ag_common.embeddings import Embedder
from ag_common.models import ContractClause
from ag_common.settings import DbSettings
from sqlalchemy import select, text

from app.schemas.ingest import TermsIngest
from app.services.contracts import embed_clauses
from app.services.ingest import ingest_terms
from tests.sample_data import add_production_days, seed_domain  # noqa: F401 (add_production_days re-exported)

DATA = Path(__file__).resolve().parent / "data"
TABLES = ("nodes", "edges", "production_plans", "inventory", "shipments", "documents", "link_proposals")


def run(fn):
    """Run `fn(session)` in one transaction against the test database."""

    async def go():
        engine = create_engine(DbSettings())
        try:
            async with create_session_factory(engine)() as session:
                result = await fn(session)
                await session.commit()
                return result
        finally:
            await engine.dispose()

    return asyncio.run(go())


def load_terms() -> dict[str, Any]:
    return json.loads((DATA / "terms.json").read_text(encoding="utf-8"))


async def clear_domain(session) -> None:
    await session.execute(text("TRUNCATE " + ", ".join(TABLES) + " CASCADE"))


async def create_domain(session) -> None:
    """Insert the test supply chain (tests/sample_data.py) through the ingest service."""
    await seed_domain(session)


async def create_terms(session, embedder: Embedder | None = None) -> None:
    """Load the test purchase terms through the ingest service; embed the clauses when `embedder` is given."""
    await ingest_terms(session, TermsIngest(**load_terms()))
    if embedder is not None:
        clauses = list((await session.scalars(select(ContractClause).where(ContractClause.embedding.is_(None)))).all())
        if clauses:
            await embed_clauses(embedder, clauses)
    await session.flush()
