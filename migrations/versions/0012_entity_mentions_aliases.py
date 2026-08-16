"""Add entity mentions and aliases for evidence-bound extraction.

Revision ID: 0012_entity_mentions_aliases
Revises: 0011_hybrid_publication_manifest
Create Date: 2026-08-15
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_entity_mentions_aliases"
down_revision: str | None = "0011_hybrid_publication_manifest"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def timestamp_column(name: str = "created_at") -> sa.Column[object]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.text("CURRENT_TIMESTAMP"),
    )


def upgrade() -> None:
    op.create_table(
        "entity_mentions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_id", sa.Uuid(), nullable=False),
        sa.Column("mention_text", sa.Text(), nullable=False),
        sa.Column("start_char", sa.Integer(), nullable=False),
        sa.Column("end_char", sa.Integer(), nullable=False),
        timestamp_column(),
        sa.CheckConstraint("mention_text <> ''", name="ck_entity_mentions_text_nonempty"),
        sa.CheckConstraint("start_char >= 0", name="ck_entity_mentions_start_nonnegative"),
        sa.CheckConstraint("end_char > start_char", name="ck_entity_mentions_span"),
        sa.ForeignKeyConstraint(
            ["entity_id"], ["entities.id"], name="fk_entity_mentions_entity", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"], ["evidence.id"], name="fk_entity_mentions_evidence", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "entity_id", "evidence_id", "start_char", "end_char",
            name="uq_entity_mentions_retry_identity",
        ),
    )
    op.create_table(
        "entity_aliases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("alias", sa.Text(), nullable=False),
        sa.Column("normalized_alias", sa.Text(), nullable=False),
        timestamp_column(),
        sa.CheckConstraint("alias <> ''", name="ck_entity_aliases_alias_nonempty"),
        sa.CheckConstraint("normalized_alias <> ''", name="ck_entity_aliases_normalized_nonempty"),
        sa.ForeignKeyConstraint(
            ["entity_id"], ["entities.id"], name="fk_entity_aliases_entity", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "entity_id", "normalized_alias", name="uq_entity_aliases_retry_identity"
        ),
    )
    op.create_index(
        "ix_entity_aliases_normalized", "entity_aliases", ["normalized_alias"]
    )


def downgrade() -> None:
    op.drop_table("entity_aliases")
    op.drop_table("entity_mentions")
