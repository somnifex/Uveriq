"""Add parent-child chunk hierarchy.

Revision ID: 0006_parent_child_chunks
Revises: 0005_ingestion_jobs
Create Date: 2026-08-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_parent_child_chunks"
down_revision: str | None = "0005_ingestion_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "chunks",
        sa.Column("kind", sa.Text(), nullable=False, server_default=sa.text("'leaf'")),
    )
    op.add_column("chunks", sa.Column("parent_chunk_id", sa.Uuid(), nullable=True))
    op.create_check_constraint(
        "ck_chunks_kind",
        "chunks",
        "kind in ('leaf', 'parent', 'child')",
    )
    op.create_check_constraint(
        "ck_chunks_parent_shape",
        "chunks",
        "(kind = 'child' and parent_chunk_id is not null) or "
        "(kind in ('leaf', 'parent') and parent_chunk_id is null)",
    )
    op.create_foreign_key(
        "fk_chunks_parent",
        "chunks",
        "chunks",
        ["parent_chunk_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_chunks_parent_chunk_id", "chunks", ["parent_chunk_id"])


def downgrade() -> None:
    op.drop_index("ix_chunks_parent_chunk_id", table_name="chunks")
    op.drop_constraint("fk_chunks_parent", "chunks", type_="foreignkey")
    op.drop_constraint("ck_chunks_parent_shape", "chunks", type_="check")
    op.drop_constraint("ck_chunks_kind", "chunks", type_="check")
    op.drop_column("chunks", "parent_chunk_id")
    op.drop_column("chunks", "kind")
