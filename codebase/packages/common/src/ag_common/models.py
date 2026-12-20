"""ORM models for the `app` database. The schema itself is owned by Alembic (backend/api/migrations)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CHAR, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Must match the migration. Changing it needs a new migration and a full reindex.
EMBEDDING_DIM = 768


class Base(DeclarativeBase):
    pass


class KnowledgeArticle(Base):
    __tablename__ = "knowledge_articles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1000))
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(60)), nullable=False, default=list, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    chunks: Mapped[list[KnowledgeChunk]] = relationship(
        back_populates="article", cascade="all, delete-orphan", order_by="KnowledgeChunk.chunk_index"
    )


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        UniqueConstraint("article_id", "chunk_index", name="uq_chunk_article_index"),
        Index(
            "ix_chunk_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_articles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_index: Mapped[int] = mapped_column(nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    embedding_model: Mapped[str | None] = mapped_column(String(100))
    # content_hash at the time of embedding; differs from content_hash when the chunk is stale
    embedded_hash: Mapped[str | None] = mapped_column(String(64))
    embedded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    article: Mapped[KnowledgeArticle] = relationship(back_populates="chunks")


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (CheckConstraint("rating IN (-1, 1)", name="ck_feedback_rating"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    message_id: Mapped[str] = mapped_column(String(200), nullable=False)
    user_id: Mapped[str] = mapped_column(String(200), nullable=False)
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# --- Domain schema (migration 0002_domain, ADR 008 and 017) ---------------------------------------------------------
# Graph: nodes and confirmed edges. Staging: documents and link proposals (BL-003, BL-005). ERP: inventory, shipments,
# production plans. Money is numeric(14,2), quantities are integers, times are timestamptz.

NOTICE_STATUSES = ("draft", "approved")
NODE_KINDS = ("site", "company", "part", "vehicle")
EDGE_KINDS = ("supplies", "supplies_part", "used_in")
EDGE_SOURCES = ("erp", "seed", "document")
PROPOSAL_STATUSES = ("proposed", "needs_clarification", "approved", "rejected")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Node(Base):
    __tablename__ = "nodes"
    __table_args__ = (
        CheckConstraint(_in("kind", NODE_KINDS), name="ck_nodes_kind"),
        UniqueConstraint("kind", "external_ref", name="uq_nodes_kind_external_ref"),
        Index("ix_nodes_name_trgm", "name", postgresql_using="gin", postgresql_ops={"name": "gin_trgm_ops"}),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    external_ref: Mapped[str | None] = mapped_column(Text)  # ERP id / DUNS
    name: Mapped[str] = mapped_column(Text, nullable=False)
    upstream_known: Mapped[bool | None] = mapped_column(Boolean)  # companies: are their sources documented?
    # The standard purchase terms that govern this supplier (FK added by 0004, BL-004).
    terms_contract_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contracts.id", name="fk_nodes_terms_contract_id")
    )
    attrs: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))


class Edge(Base):
    __tablename__ = "edges"
    __table_args__ = (
        CheckConstraint(_in("kind", EDGE_KINDS), name="ck_edges_kind"),
        CheckConstraint(_in("source", EDGE_SOURCES), name="ck_edges_source"),
        # ADR 017: ERP and seed links name their record; document links carry evidence through proposal_id.
        CheckConstraint(
            "(source IN ('erp', 'seed') AND source_ref IS NOT NULL) OR (source = 'document' AND source_ref IS NULL)",
            name="ck_edges_source_ref",
        ),
        Index(
            "uq_edges_src_dst_kind_material",
            "src_id",
            "dst_id",
            "kind",
            text("coalesce(material, '')"),
            unique=True,
        ),
        Index("ix_edges_dst_kind", "dst_id", "kind"),
        Index("ix_edges_src_kind", "src_id", "kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    src_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("nodes.id"), nullable=False)  # upstream
    dst_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("nodes.id"), nullable=False)  # downstream
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    material: Mapped[str | None] = mapped_column(Text)
    qty: Mapped[Decimal | None] = mapped_column(Numeric)  # used_in: parts per vehicle
    source: Mapped[str] = mapped_column(Text, nullable=False)
    source_ref: Mapped[str | None] = mapped_column(Text)
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("link_proposals.id"), unique=True
    )
    confirmed_by: Mapped[str | None] = mapped_column(Text)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("nodes.id"))
    gcs_uri: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False, unique=True)
    mime: Mapped[str] = mapped_column(Text, nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer)
    uploaded_by: Mapped[str | None] = mapped_column(Text)
    filename: Mapped[str | None] = mapped_column(Text)  # 0003
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )  # 0003


class LinkProposal(Base):
    __tablename__ = "link_proposals"
    __table_args__ = (
        CheckConstraint(_in("status", PROPOSAL_STATUSES), name="ck_link_proposals_status"),
        Index("ix_link_proposals_document_status", "document_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    page_no: Mapped[int | None] = mapped_column(Integer)
    kind: Mapped[str | None] = mapped_column(Text)
    src_raw: Mapped[str | None] = mapped_column(Text)
    dst_raw: Mapped[str | None] = mapped_column(Text)
    part_raw: Mapped[str | None] = mapped_column(Text)
    material: Mapped[str | None] = mapped_column(Text)  # 0003
    part_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("nodes.id"))  # 0003
    src_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("nodes.id"))
    dst_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("nodes.id"))
    status: Mapped[str] = mapped_column(Text, nullable=False, default="proposed", server_default="proposed")
    candidates: Mapped[dict | list | None] = mapped_column(JSONB)
    evidence_quote: Mapped[str | None] = mapped_column(Text)
    evidence_box: Mapped[dict | list | None] = mapped_column(JSONB)  # normalized 0-1000
    confidence: Mapped[float | None] = mapped_column(Float(precision=24))  # real
    extracted_by_model: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )  # 0003


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (PrimaryKeyConstraint("part_id", "location", name="pk_inventory"),)

    part_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("nodes.id"), nullable=False)
    location: Mapped[str] = mapped_column(Text, nullable=False)
    on_hand_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Shipment(Base):
    __tablename__ = "shipments"
    __table_args__ = (Index("ix_shipments_part_eta", "part_id", "eta"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    part_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("nodes.id"), nullable=False)
    qty: Mapped[int] = mapped_column(Integer, nullable=False)
    eta: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)


class ProductionPlan(Base):
    __tablename__ = "production_plans"
    __table_args__ = (PrimaryKeyConstraint("vehicle_id", "line", name="pk_production_plans"),)

    vehicle_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("nodes.id"), nullable=False)
    line: Mapped[str] = mapped_column(Text, nullable=False)
    daily_build_rate: Mapped[int] = mapped_column(Integer, nullable=False)
    weekly_revenue_usd: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)


class Contract(Base):
    """Standard purchase terms (BL-004). Unique by (title, version)."""

    __tablename__ = "contracts"
    __table_args__ = (UniqueConstraint("title", "version", name="uq_contracts_title_version"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    effective_date: Mapped[date | None] = mapped_column(Date)

    clauses: Mapped[list[ContractClause]] = relationship(back_populates="contract")


class ContractClause(Base):
    __tablename__ = "contract_clauses"
    __table_args__ = (
        UniqueConstraint("contract_id", "clause_no", name="uq_contract_clauses_contract_clause_no"),
        Index("ix_contract_clauses_topics", "topics", postgresql_using="gin"),
        Index(
            "ix_contract_clauses_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False
    )
    clause_no: Mapped[str] = mapped_column(Text, nullable=False)
    heading: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    topics: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list, server_default="{}")
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))

    contract: Mapped[Contract] = relationship(back_populates="clauses")


class NoticeDraft(Base):
    """A draft notice to a supplier. Nothing is ever sent (C1); approval is a person's click."""

    __tablename__ = "notice_drafts"
    __table_args__ = (
        CheckConstraint(_in("status", NOTICE_STATUSES), name="ck_notice_drafts_status"),
        Index("ix_notice_drafts_session_id", "session_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[str] = mapped_column(Text, nullable=False)
    supplier_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("nodes.id"), nullable=False)
    site: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    clause_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="draft", server_default="draft")
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class ModelCall(Base):
    """One model call of a chat turn (BL-006): model, why that model, time and estimated cost, next to the same tokens
    priced at the strong model. Costs are estimates from list prices; a call the agents service could not price
    stores 0 for both. Written by the agents service in one batch per turn; the call id makes a retry harmless."""

    __tablename__ = "model_calls"
    __table_args__ = (
        CheckConstraint(
            "input_tokens >= 0 AND output_tokens >= 0 AND latency_ms >= 0 AND cost_usd >= 0 AND baseline_cost_usd >= 0",
            name="ck_model_calls_non_negative",
        ),
        Index("ix_model_calls_session_seq", "session_id", "seq"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)  # chosen by the sender
    # Insert order. created_at is the transaction time, so every call of one batch shares it; seq keeps the order sent.
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False, unique=True)
    session_id: Mapped[str] = mapped_column(Text, nullable=False)
    message_id: Mapped[str] = mapped_column(Text, nullable=False)
    purpose: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    route: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    escalated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False, default=0)
    baseline_cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
