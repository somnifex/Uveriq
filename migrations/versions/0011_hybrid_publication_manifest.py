"""Add vector generation pointer to the document publication manifest.

Revision ID: 0011_hybrid_publication_manifest
Revises: 0010_document_publications
Create Date: 2026-08-15
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_hybrid_publication_manifest"
down_revision: str | None = "0010_document_publications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "document_publications",
        sa.Column("vector_generation_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "document_publication_history",
        sa.Column("vector_generation_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_document_publications_vector_generation",
        "document_publications",
        "index_generations",
        ["document_version_id", "vector_generation_id"],
        ["document_version_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_document_publication_history_vector_generation",
        "document_publication_history",
        "index_generations",
        ["document_version_id", "vector_generation_id"],
        ["document_version_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_document_publication_history_vector_generation",
        "document_publication_history",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_document_publications_vector_generation",
        "document_publications",
        type_="foreignkey",
    )
    op.drop_column("document_publication_history", "vector_generation_id")
    op.drop_column("document_publications", "vector_generation_id")
