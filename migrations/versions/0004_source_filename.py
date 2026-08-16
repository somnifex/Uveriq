"""Preserve the original source filename.

Revision ID: 0004_source_filename
Revises: 0003_projection_evidence
Create Date: 2026-08-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_source_filename"
down_revision: str | None = "0003_projection_evidence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("source_files", sa.Column("original_filename", sa.Text(), nullable=True))
    op.execute(
        "update source_files set original_filename = regexp_replace(object_key, '^.*/', '') "
        "where original_filename is null"
    )
    op.alter_column("source_files", "original_filename", nullable=False)
    op.create_check_constraint(
        "ck_source_files_original_filename_nonempty",
        "source_files",
        "original_filename <> ''",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_source_files_original_filename_nonempty",
        "source_files",
        type_="check",
    )
    op.drop_column("source_files", "original_filename")
