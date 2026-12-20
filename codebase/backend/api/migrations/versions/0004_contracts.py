"""Standard purchase terms and notice drafts (BL-004): contracts, contract_clauses, notice_drafts, and the foreign
key from nodes.terms_contract_id to contracts.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "contracts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("version", sa.Text(), nullable=False),
        sa.Column("effective_date", sa.Date()),
        sa.UniqueConstraint("title", "version", name="uq_contracts_title_version"),
    )
    op.create_table(
        "contract_clauses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "contract_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("contracts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("clause_no", sa.Text(), nullable=False),
        sa.Column("heading", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("topics", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("embedding", Vector(768)),
        sa.UniqueConstraint("contract_id", "clause_no", name="uq_contract_clauses_contract_clause_no"),
    )
    op.create_index("ix_contract_clauses_topics", "contract_clauses", ["topics"], postgresql_using="gin")
    op.create_index(
        "ix_contract_clauses_embedding_hnsw",
        "contract_clauses",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.create_table(
        "notice_drafts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("session_id", sa.Text(), nullable=False),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nodes.id"), nullable=False),
        sa.Column("site", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("clause_ids", postgresql.ARRAY(postgresql.UUID(as_uuid=True)), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="draft"),
        sa.Column("idempotency_key", sa.Text(), nullable=False, unique=True),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("status IN ('draft', 'approved')", name="ck_notice_drafts_status"),
    )
    op.create_index("ix_notice_drafts_session_id", "notice_drafts", ["session_id"])
    op.create_foreign_key("fk_nodes_terms_contract_id", "nodes", "contracts", ["terms_contract_id"], ["id"])


def downgrade() -> None:
    op.drop_constraint("fk_nodes_terms_contract_id", "nodes", type_="foreignkey")
    op.drop_table("notice_drafts")
    op.drop_table("contract_clauses")
    op.drop_table("contracts")
