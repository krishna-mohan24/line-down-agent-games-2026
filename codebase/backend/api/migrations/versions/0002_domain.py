"""Domain schema (ADR 008, 017): graph (nodes, edges), staging (documents, link_proposals), ERP (inventory,
shipments, production_plans), pg_trgm for entity resolution.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    # On Cloud SQL, users created through the API belong to cloudsqlsuperuser and may create this extension.
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "nodes",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("external_ref", sa.Text()),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("upstream_known", sa.Boolean()),
        # FK to contracts(id) is added by 0003_contracts_activity, which creates that table.
        sa.Column("terms_contract_id", UUID),
        sa.Column("attrs", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.CheckConstraint("kind IN ('site', 'company', 'part', 'vehicle')", name="ck_nodes_kind"),
        sa.UniqueConstraint("kind", "external_ref", name="uq_nodes_kind_external_ref"),
    )
    op.create_index(
        "ix_nodes_name_trgm", "nodes", ["name"], postgresql_using="gin", postgresql_ops={"name": "gin_trgm_ops"}
    )

    op.create_table(
        "documents",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("company_id", UUID, sa.ForeignKey("nodes.id")),
        sa.Column("gcs_uri", sa.Text(), nullable=False),
        sa.Column("sha256", sa.CHAR(64), nullable=False),
        sa.Column("mime", sa.Text(), nullable=False),
        sa.Column("page_count", sa.Integer()),
        sa.Column("uploaded_by", sa.Text()),
        sa.UniqueConstraint("sha256", name="uq_documents_sha256"),
    )

    op.create_table(
        "link_proposals",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("document_id", UUID, sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_no", sa.Integer()),
        sa.Column("kind", sa.Text()),
        sa.Column("src_raw", sa.Text()),
        sa.Column("dst_raw", sa.Text()),
        sa.Column("part_raw", sa.Text()),
        sa.Column("src_id", UUID, sa.ForeignKey("nodes.id")),
        sa.Column("dst_id", UUID, sa.ForeignKey("nodes.id")),
        sa.Column("status", sa.Text(), nullable=False, server_default="proposed"),
        sa.Column("candidates", postgresql.JSONB()),
        sa.Column("evidence_quote", sa.Text()),
        sa.Column("evidence_box", postgresql.JSONB()),
        sa.Column("confidence", sa.REAL()),
        sa.Column("extracted_by_model", sa.Text()),
        sa.Column("decided_by", sa.Text()),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('proposed', 'needs_clarification', 'approved', 'rejected')", name="ck_link_proposals_status"
        ),
    )
    op.create_index("ix_link_proposals_document_status", "link_proposals", ["document_id", "status"])

    op.create_table(
        "edges",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("src_id", UUID, sa.ForeignKey("nodes.id"), nullable=False),
        sa.Column("dst_id", UUID, sa.ForeignKey("nodes.id"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("material", sa.Text()),
        sa.Column("qty", sa.Numeric()),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_ref", sa.Text()),
        sa.Column("proposal_id", UUID, sa.ForeignKey("link_proposals.id")),
        sa.Column("confirmed_by", sa.Text()),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("kind IN ('supplies', 'supplies_part', 'used_in')", name="ck_edges_kind"),
        sa.CheckConstraint("source IN ('erp', 'seed', 'document')", name="ck_edges_source"),
        sa.CheckConstraint(
            "(source IN ('erp', 'seed') AND source_ref IS NOT NULL) OR (source = 'document' AND source_ref IS NULL)",
            name="ck_edges_source_ref",
        ),
        sa.UniqueConstraint("proposal_id", name="uq_edges_proposal_id"),
    )
    op.create_index(
        "uq_edges_src_dst_kind_material",
        "edges",
        ["src_id", "dst_id", "kind", sa.text("coalesce(material, '')")],
        unique=True,
    )
    op.create_index("ix_edges_dst_kind", "edges", ["dst_id", "kind"])
    op.create_index("ix_edges_src_kind", "edges", ["src_id", "kind"])

    op.create_table(
        "inventory",
        sa.Column("part_id", UUID, sa.ForeignKey("nodes.id"), nullable=False),
        sa.Column("location", sa.Text(), nullable=False),
        sa.Column("on_hand_qty", sa.Integer(), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("part_id", "location", name="pk_inventory"),
    )

    op.create_table(
        "shipments",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("part_id", UUID, sa.ForeignKey("nodes.id"), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False),
        sa.Column("eta", sa.Date(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
    )
    op.create_index("ix_shipments_part_eta", "shipments", ["part_id", "eta"])

    op.create_table(
        "production_plans",
        sa.Column("vehicle_id", UUID, sa.ForeignKey("nodes.id"), nullable=False),
        sa.Column("line", sa.Text(), nullable=False),
        sa.Column("daily_build_rate", sa.Integer(), nullable=False),
        sa.Column("weekly_revenue_usd", sa.Numeric(14, 2), nullable=False),
        sa.PrimaryKeyConstraint("vehicle_id", "line", name="pk_production_plans"),
    )


def downgrade() -> None:
    # Indexes go with their tables. Drop order follows the foreign keys.
    op.drop_table("production_plans")
    op.drop_table("shipments")
    op.drop_table("inventory")
    op.drop_table("edges")
    op.drop_table("link_proposals")
    op.drop_table("documents")
    op.drop_table("nodes")
    # pg_trgm is left in place: other database objects may use it (same rule as 0001's vector extension).
