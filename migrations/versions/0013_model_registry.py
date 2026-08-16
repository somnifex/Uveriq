"""Add a model registry for supply-chain license and approval tracking.

Revision ID: 0013_model_registry
Revises: 0012_entity_mentions_aliases
Create Date: 2026-08-15
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_model_registry"
down_revision: str | None = "0012_entity_mentions_aliases"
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
        "model_registry",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("revision", sa.Text(), nullable=True),
        sa.Column("dimensions", sa.Integer(), nullable=True),
        sa.Column("license", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("approval_state", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("approved_by", sa.Text(), nullable=True),
        timestamp_column(),
        sa.CheckConstraint("provider <> ''", name="ck_model_registry_provider_nonempty"),
        sa.CheckConstraint("model <> ''", name="ck_model_registry_model_nonempty"),
        sa.CheckConstraint(
            "approval_state in ('pending', 'approved', 'rejected')",
            name="ck_model_registry_approval_state",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "model", "revision", name="uq_model_registry_identity"),
    )


def downgrade() -> None:
    op.drop_table("model_registry")
