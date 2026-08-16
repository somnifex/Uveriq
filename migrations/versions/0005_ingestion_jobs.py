"""Create bounded ingestion job state.

Revision ID: 0005_ingestion_jobs
Revises: 0004_source_filename
Create Date: 2026-08-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_ingestion_jobs"
down_revision: str | None = "0004_source_filename"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_file_id", sa.Uuid(), nullable=False),
        sa.Column("stage", sa.Text(), nullable=False),
        sa.Column("processor_name", sa.Text(), nullable=False),
        sa.Column("processor_version", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'queued'")),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.Text(), nullable=True),
        sa.Column("output_canonical_document_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("stage <> ''", name="ck_ingestion_jobs_stage_nonempty"),
        sa.CheckConstraint("processor_name <> ''", name="ck_ingestion_jobs_processor_nonempty"),
        sa.CheckConstraint("processor_version <> ''", name="ck_ingestion_jobs_version_nonempty"),
        sa.CheckConstraint(
            "status in ('queued', 'running', 'retryable', 'failed', 'succeeded')",
            name="ck_ingestion_jobs_status",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_ingestion_jobs_attempt_nonnegative"),
        sa.CheckConstraint("max_attempts > 0", name="ck_ingestion_jobs_max_attempts_positive"),
        sa.CheckConstraint(
            "attempt_count <= max_attempts",
            name="ck_ingestion_jobs_attempt_budget",
        ),
        sa.ForeignKeyConstraint(
            ["source_file_id"],
            ["source_files.id"],
            name="fk_ingestion_jobs_source_file",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["output_canonical_document_id"],
            ["canonical_documents.id"],
            name="fk_ingestion_jobs_canonical_output",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_file_id",
            "stage",
            "processor_name",
            "processor_version",
            name="uq_ingestion_jobs_processor_identity",
        ),
    )
    op.create_index("ix_ingestion_jobs_status_next_attempt", "ingestion_jobs", ["status", "next_attempt_at"])


def downgrade() -> None:
    op.drop_table("ingestion_jobs")
