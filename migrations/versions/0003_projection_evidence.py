"""Create projection and evidence provenance tables.

Revision ID: 0003_projection_evidence
Revises: 0002_authoritative_documents
Create Date: 2026-08-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_projection_evidence"
down_revision: str | None = "0002_authoritative_documents"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def timestamp_column() -> sa.Column[object]:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.text("CURRENT_TIMESTAMP"),
    )


def upgrade() -> None:
    op.create_table(
        "ingestion_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("knowledge_base_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("strategy", sa.Text(), nullable=False),
        sa.Column(
            "configuration",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("configuration_sha256", sa.String(length=64), nullable=False),
        timestamp_column(),
        sa.CheckConstraint("name <> ''", name="ck_ingestion_profiles_name_nonempty"),
        sa.CheckConstraint("version > 0", name="ck_ingestion_profiles_version_positive"),
        sa.CheckConstraint(
            "strategy in ('fixed-token', 'structure-aware', 'parent-child', 'table-aware', "
            "'semantic', 'faq-aware', 'clause-aware', 'code-aware')",
            name="ck_ingestion_profiles_strategy",
        ),
        sa.CheckConstraint(
            "configuration_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_ingestion_profiles_configuration_sha256",
        ),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"],
            ["knowledge_bases.id"],
            name="fk_ingestion_profiles_knowledge_base",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "knowledge_base_id",
            "name",
            "version",
            name="uq_ingestion_profiles_knowledge_base_name_version",
        ),
    )
    op.create_index(
        "ix_ingestion_profiles_knowledge_base_id",
        "ingestion_profiles",
        ["knowledge_base_id"],
    )

    op.create_table(
        "chunk_projections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("canonical_document_id", sa.Uuid(), nullable=False),
        sa.Column("ingestion_profile_id", sa.Uuid(), nullable=False),
        sa.Column("chunker_name", sa.Text(), nullable=False),
        sa.Column("chunker_version", sa.Text(), nullable=False),
        sa.Column("configuration_sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'pending'")),
        timestamp_column(),
        sa.CheckConstraint("chunker_name <> ''", name="ck_chunk_projections_name_nonempty"),
        sa.CheckConstraint("chunker_version <> ''", name="ck_chunk_projections_version_nonempty"),
        sa.CheckConstraint(
            "configuration_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_chunk_projections_configuration_sha256",
        ),
        sa.CheckConstraint(
            "status in ('pending', 'building', 'ready', 'failed')",
            name="ck_chunk_projections_status",
        ),
        sa.ForeignKeyConstraint(
            ["canonical_document_id"],
            ["canonical_documents.id"],
            name="fk_chunk_projections_canonical_document",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ingestion_profile_id"],
            ["ingestion_profiles.id"],
            name="fk_chunk_projections_ingestion_profile",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "canonical_document_id",
            "ingestion_profile_id",
            "chunker_name",
            "chunker_version",
            "configuration_sha256",
            name="uq_chunk_projections_reproducible_identity",
        ),
    )
    op.create_index(
        "ix_chunk_projections_canonical_document_id",
        "chunk_projections",
        ["canonical_document_id"],
    )

    op.create_table(
        "chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("chunk_projection_id", sa.Uuid(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        timestamp_column(),
        sa.CheckConstraint("ordinal >= 0", name="ck_chunks_ordinal_nonnegative"),
        sa.CheckConstraint("content <> ''", name="ck_chunks_content_nonempty"),
        sa.CheckConstraint("token_count > 0", name="ck_chunks_token_count_positive"),
        sa.ForeignKeyConstraint(
            ["chunk_projection_id"],
            ["chunk_projections.id"],
            name="fk_chunks_chunk_projection",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chunk_projection_id", "ordinal", name="uq_chunks_projection_ordinal"),
    )

    op.create_table(
        "chunk_spans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("chunk_id", sa.Uuid(), nullable=False),
        sa.Column("document_node_id", sa.Uuid(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("start_char", sa.Integer(), nullable=False),
        sa.Column("end_char", sa.Integer(), nullable=False),
        sa.CheckConstraint("ordinal >= 0", name="ck_chunk_spans_ordinal_nonnegative"),
        sa.CheckConstraint("start_char >= 0", name="ck_chunk_spans_start_nonnegative"),
        sa.CheckConstraint("end_char > start_char", name="ck_chunk_spans_nonempty"),
        sa.ForeignKeyConstraint(
            ["chunk_id"],
            ["chunks.id"],
            name="fk_chunk_spans_chunk",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_node_id"],
            ["document_nodes.id"],
            name="fk_chunk_spans_document_node",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chunk_id", "ordinal", name="uq_chunk_spans_chunk_ordinal"),
        sa.UniqueConstraint(
            "chunk_id",
            "document_node_id",
            "start_char",
            "end_char",
            name="uq_chunk_spans_range",
        ),
    )

    op.create_table(
        "evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("canonical_document_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_key_sha256", sa.String(length=64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        timestamp_column(),
        sa.CheckConstraint(
            "evidence_key_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_evidence_key_sha256",
        ),
        sa.CheckConstraint("text <> ''", name="ck_evidence_text_nonempty"),
        sa.CheckConstraint("content_sha256 ~ '^[0-9a-f]{64}$'", name="ck_evidence_content_sha256"),
        sa.ForeignKeyConstraint(
            ["canonical_document_id"],
            ["canonical_documents.id"],
            name="fk_evidence_canonical_document",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "canonical_document_id",
            "evidence_key_sha256",
            name="uq_evidence_canonical_key",
        ),
    )
    op.create_index("ix_evidence_canonical_document_id", "evidence", ["canonical_document_id"])

    op.create_table(
        "evidence_spans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("evidence_id", sa.Uuid(), nullable=False),
        sa.Column("document_node_id", sa.Uuid(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("start_char", sa.Integer(), nullable=False),
        sa.Column("end_char", sa.Integer(), nullable=False),
        sa.Column(
            "source_location",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.CheckConstraint("ordinal >= 0", name="ck_evidence_spans_ordinal_nonnegative"),
        sa.CheckConstraint("start_char >= 0", name="ck_evidence_spans_start_nonnegative"),
        sa.CheckConstraint("end_char > start_char", name="ck_evidence_spans_nonempty"),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["evidence.id"],
            name="fk_evidence_spans_evidence",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_node_id"],
            ["document_nodes.id"],
            name="fk_evidence_spans_document_node",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("evidence_id", "ordinal", name="uq_evidence_spans_evidence_ordinal"),
        sa.UniqueConstraint(
            "evidence_id",
            "document_node_id",
            "start_char",
            "end_char",
            name="uq_evidence_spans_range",
        ),
    )


def downgrade() -> None:
    op.drop_table("evidence_spans")
    op.drop_table("evidence")
    op.drop_table("chunk_spans")
    op.drop_table("chunks")
    op.drop_table("chunk_projections")
    op.drop_table("ingestion_profiles")
