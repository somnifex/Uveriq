"""Create rebuildable index generation metadata.

Revision ID: 0007_index_generations
Revises: 0006_parent_child_chunks
Create Date: 2026-08-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_index_generations"
down_revision: str | None = "0006_parent_child_chunks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "index_generations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("chunk_projection_id", sa.Uuid(), nullable=False),
        sa.Column("backend", sa.Text(), nullable=False),
        sa.Column("schema_version", sa.Text(), nullable=False),
        sa.Column("index_name", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'building'")),
        sa.Column("item_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_error_code", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("backend <> ''", name="ck_index_generations_backend_nonempty"),
        sa.CheckConstraint("schema_version <> ''", name="ck_index_generations_schema_nonempty"),
        sa.CheckConstraint("index_name <> ''", name="ck_index_generations_name_nonempty"),
        sa.CheckConstraint(
            "status in ('building', 'ready', 'failed')",
            name="ck_index_generations_status",
        ),
        sa.CheckConstraint("item_count >= 0", name="ck_index_generations_count_nonnegative"),
        sa.ForeignKeyConstraint(
            ["chunk_projection_id"], ["chunk_projections.id"],
            name="fk_index_generations_projection", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "chunk_projection_id", "backend", "schema_version",
            name="uq_index_generations_identity",
        ),
    )
    op.create_index("ix_index_generations_status", "index_generations", ["status"])


def downgrade() -> None:
    op.drop_table("index_generations")
