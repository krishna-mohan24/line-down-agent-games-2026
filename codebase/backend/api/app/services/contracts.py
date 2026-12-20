"""Clause lookup in the standard purchase terms (BL-004; ADR 006). Read only.

The terms enter through `POST /api/ingest/terms` (ADR 018), which stores the clauses without vectors and calls no
embedding service; the first semantic lookup embeds the clauses that have none.

Order of matching:
1. `topics`: clauses whose tags overlap the asked topics (array overlap, uses the GIN index), `match: "topics"`.
2. else `q`: pgvector cosine similarity on the clause embedding, `score = 1 - distance`, kept when
   `score >= min_score`, best `top_k`, `match: "semantic"`.
3. else an empty list, `match: "none"`: the agent says "no clause covers this" and never invents one (F5, g13).

The default `min_score` is DEFAULT_MIN_SCORE; the value was checked against the seed with the real embedding model
(see the backend handoff note).
"""

from __future__ import annotations

import re
import uuid

from ag_common.embeddings import Embedder
from ag_common.models import Contract, ContractClause, Node
from sqlalchemy import Text, cast, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.schemas.contracts import TOPICS, Clause, ClauseLookup, ContractRef

# Measured with gemini-embedding-001 on the seeded terms (30 queries, best hit): on-topic 0.71-0.81 (a few short or
# loose ones 0.65-0.69), off-topic 0.51-0.70 ("terminate for convenience" 0.68-0.70 lands on termination for cause,
# "volume rebate" 0.59, "price increase" 0.57). 0.55 lets every off-topic query through; 0.70 separates them, with a
# thin margin on the termination wording, so the agent's verbatim-quote check stays the last guard.
DEFAULT_MIN_SCORE = 0.70
DEFAULT_TOP_K = 5


def clause_sort_key(clause_no: str) -> list[int | str]:
    """7.2 before 11.1: compare the dotted numbers as numbers."""
    return [int(p) if p.isdigit() else p for p in re.split(r"\.", clause_no)]


def embedding_text(heading: str, body: str) -> str:
    return f"{heading}. {body}"


async def embed_clauses(embedder: Embedder, clauses: list[ContractClause]) -> None:
    """Set the embedding of each clause (heading + body). The caller commits."""
    vectors = await embedder.embed([embedding_text(c.heading, c.body) for c in clauses], task_type="RETRIEVAL_DOCUMENT")
    for clause, vector in zip(clauses, vectors, strict=True):
        clause.embedding = vector


def to_clause(c: ContractClause, score: float | None = None) -> Clause:
    return Clause(clause_no=c.clause_no, heading=c.heading, topics=list(c.topics), body=c.body, score=score)


async def contract_for(session: AsyncSession, supplier_id: uuid.UUID | None) -> Contract | None:
    """The terms that govern a supplier; without `supplier_id`, the only (latest) contract."""
    if supplier_id is not None:
        node = await session.get(Node, supplier_id)
        if node is None:
            raise ApiError(404, "Supplier not found.", code="supplier_not_found")
        return await session.get(Contract, node.terms_contract_id) if node.terms_contract_id else None
    return await session.scalar(
        select(Contract).order_by(Contract.effective_date.desc().nulls_last(), Contract.version.desc()).limit(1)
    )


async def lookup(
    session: AsyncSession,
    embedder: Embedder,
    topics: list[str],
    q: str | None,
    supplier_id: uuid.UUID | None,
    top_k: int,
    min_score: float,
) -> ClauseLookup:
    bad = [t for t in topics if t not in TOPICS]
    if bad:
        raise ApiError(
            400, f"Unknown topic '{bad[0]}'. Use one of: {', '.join(TOPICS)}.", code="invalid_topic"
        )
    if not topics and not q:
        raise ApiError(422, "Give at least one of 'topics' or 'q'.", code="invalid_request")

    contract = await contract_for(session, supplier_id)
    if contract is None:
        return ClauseLookup(contract=None, match="none", items=[])
    ref = ContractRef(id=contract.id, title=contract.title, version=contract.version)

    if topics:
        rows = (
            await session.scalars(
                select(ContractClause).where(
                    ContractClause.contract_id == contract.id, ContractClause.topics.op("&&")(cast(topics, ARRAY(Text)))
                )
            )
        ).all()
        if rows:
            rows = sorted(rows, key=lambda c: clause_sort_key(c.clause_no))
            return ClauseLookup(contract=ref, match="topics", items=[to_clause(c) for c in rows])

    if q:
        try:
            # The migration stores the clauses without a vector (it never calls Vertex AI); the first semantic
            # lookup embeds them (idempotent: only those still missing).
            unembedded = list(
                (
                    await session.scalars(
                        select(ContractClause).where(
                            ContractClause.contract_id == contract.id, ContractClause.embedding.is_(None)
                        )
                    )
                ).all()
            )
            if unembedded:
                await embed_clauses(embedder, unembedded)
                await session.commit()
            [vector] = await embedder.embed([q], task_type="RETRIEVAL_QUERY")
        except Exception as exc:
            await session.rollback()
            raise ApiError(
                503, "Clause search is unavailable. Try again.", code="embedding_unavailable", retryable=True
            ) from exc
        distance = ContractClause.embedding.cosine_distance(vector)
        rows = (
            await session.execute(
                select(ContractClause, (1 - distance).label("score"))
                .where(ContractClause.contract_id == contract.id, ContractClause.embedding.is_not(None))
                .order_by(distance)
                .limit(top_k)
            )
        ).all()
        items = [to_clause(c, round(float(score), 4)) for c, score in rows if score >= min_score]
        if items:
            return ClauseLookup(contract=ref, match="semantic", items=items)

    return ClauseLookup(contract=ref, match="none", items=[])
