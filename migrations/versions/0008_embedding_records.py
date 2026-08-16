"""Create rebuildable embedding records.

Revision ID: 0008_embedding_records
Revises: 0007_index_generations
Create Date: 2026-08-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_embedding_records"
down_revision: str | None = "0007_index_generations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "embedding_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("chunk_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("model_version", sa.Text(), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("vector", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("provider <> ''", name="ck_embedding_records_provider_nonempty"),
        sa.CheckConstraint("model <> ''", name="ck_embedding_records_model_nonempty"),
        sa.CheckConstraint("model_version <> ''", name="ck_embedding_records_version_nonempty"),
        sa.CheckConstraint("dimensions > 0", name="ck_embedding_records_dimensions_positive"),
        sa.CheckConstraint(
            "content_sha256 ~ '^[0-9a-f]{64}$'", name="ck_embedding_records_content_sha256"
        ),
        sa.ForeignKeyConstraint(
            ["chunk_id"], ["chunks.id"], name="fk_embedding_records_chunk", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "chunk_id", "provider", "model", "model_version", "dimensions", "content_sha256",
            name="uq_embedding_records_identity",
        ),
    )
    op.create_index("ix_embedding_records_chunk_id", "embedding_records", ["chunk_id"])


def downgrade() -> None:
    op.drop_table("embedding_records")
