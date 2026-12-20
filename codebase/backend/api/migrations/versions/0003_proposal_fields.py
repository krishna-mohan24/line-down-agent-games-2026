"""Proposal and document fields for document uploads (BL-003): link_proposals.material, part_id, created_at;
documents.filename, created_at.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-18
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("link_proposals", sa.Column("material", sa.Text()))
    op.add_column(
        "link_proposals",
        sa.Column("part_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nodes.id", name="fk_link_proposals_part_id")),
    )
    op.add_column(
        "link_proposals",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.add_column("documents", sa.Column("filename", sa.Text()))
    op.add_column(
        "documents", sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"))
    )


def downgrade() -> None:
    op.drop_column("documents", "created_at")
    op.drop_column("documents", "filename")
    op.drop_column("link_proposals", "created_at")
    op.drop_column("link_proposals", "part_id")
    op.drop_column("link_proposals", "material")
