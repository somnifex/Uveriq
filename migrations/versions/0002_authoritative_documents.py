"""Create authoritative document and canonical knowledge tables.

Revision ID: 0002_authoritative_documents
Revises: 0001_database_baseline
Create Date: 2026-08-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_authoritative_documents"
down_revision: str | None = "0001_database_baseline"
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
        "knowledge_bases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        timestamp_column(),
        sa.CheckConstraint("slug <> ''", name="ck_knowledge_bases_slug_nonempty"),
        sa.CheckConstraint("name <> ''", name="ck_knowledge_bases_name_nonempty"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "slug", name="uq_knowledge_bases_tenant_slug"),
    )
    op.create_index("ix_knowledge_bases_tenant_id", "knowledge_bases", ["tenant_id"])

    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("knowledge_base_id", sa.Uuid(), nullable=False),
        sa.Column("external_key", sa.Text(), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        timestamp_column(),
        sa.CheckConstraint("title <> ''", name="ck_documents_title_nonempty"),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"],
            ["knowledge_bases.id"],
            name="fk_documents_knowledge_base",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "knowledge_base_id",
            "external_key",
            name="uq_documents_knowledge_base_external_key",
        ),
    )
    op.create_index("ix_documents_knowledge_base_id", "documents", ["knowledge_base_id"])

    op.create_table(
        "document_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("source_checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'pending'")),
        timestamp_column(),
        sa.CheckConstraint("version_number > 0", name="ck_document_versions_version_positive"),
        sa.CheckConstraint(
            "source_checksum_sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_document_versions_sha256",
        ),
        sa.CheckConstraint(
            "status in ('pending', 'processing', 'ready', 'failed')",
            name="ck_document_versions_status",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name="fk_document_versions_document",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "document_id",
            "version_number",
            name="uq_document_versions_document_number",
        ),
        sa.UniqueConstraint(
            "document_id",
            "source_checksum_sha256",
            name="uq_document_versions_document_checksum",
        ),
    )
    op.create_index("ix_document_versions_document_id", "document_versions", ["document_id"])

    op.create_table(
        "source_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("object_key", sa.Text(), nullable=False),
        sa.Column("media_type", sa.Text(), nullable=False),
        sa.Column("byte_size", sa.BigInteger(), nullable=False),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
        timestamp_column(),
        sa.CheckConstraint("object_key <> ''", name="ck_source_files_object_key_nonempty"),
        sa.CheckConstraint("media_type <> ''", name="ck_source_files_media_type_nonempty"),
        sa.CheckConstraint("byte_size >= 0", name="ck_source_files_byte_size_nonnegative"),
        sa.CheckConstraint("checksum_sha256 ~ '^[0-9a-f]{64}$'", name="ck_source_files_sha256"),
        sa.ForeignKeyConstraint(
            ["document_version_id"],
            ["document_versions.id"],
            name="fk_source_files_document_version",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_version_id", name="uq_source_files_document_version"),
        sa.UniqueConstraint("object_key", name="uq_source_files_object_key"),
    )

    op.create_table(
        "canonical_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("canonical_format", sa.Text(), nullable=False),
        sa.Column("schema_version", sa.Text(), nullable=False),
        sa.Column("parser_name", sa.Text(), nullable=False),
        sa.Column("parser_version", sa.Text(), nullable=False),
        timestamp_column(),
        sa.CheckConstraint("canonical_format <> ''", name="ck_canonical_documents_format_nonempty"),
        sa.CheckConstraint("schema_version <> ''", name="ck_canonical_documents_schema_nonempty"),
        sa.CheckConstraint("parser_name <> ''", name="ck_canonical_documents_parser_name_nonempty"),
        sa.CheckConstraint(
            "parser_version <> ''",
            name="ck_canonical_documents_parser_version_nonempty",
        ),
        sa.ForeignKeyConstraint(
            ["document_version_id"],
            ["document_versions.id"],
            name="fk_canonical_documents_document_version",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "document_version_id",
            "canonical_format",
            "schema_version",
            "parser_name",
            "parser_version",
            name="uq_canonical_documents_parser_identity",
        ),
    )
    op.create_index(
        "ix_canonical_documents_document_version_id",
        "canonical_documents",
        ["document_version_id"],
    )

    op.create_table(
        "document_nodes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("canonical_document_id", sa.Uuid(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "source_location",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        timestamp_column(),
        sa.CheckConstraint("ordinal >= 0", name="ck_document_nodes_ordinal_nonnegative"),
        sa.CheckConstraint("kind <> ''", name="ck_document_nodes_kind_nonempty"),
        sa.CheckConstraint("content <> ''", name="ck_document_nodes_content_nonempty"),
        sa.ForeignKeyConstraint(
            ["canonical_document_id"],
            ["canonical_documents.id"],
            name="fk_document_nodes_canonical_document",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "canonical_document_id",
            "ordinal",
            name="uq_document_nodes_canonical_ordinal",
        ),
    )
    op.create_index(
        "ix_document_nodes_canonical_document_id",
        "document_nodes",
        ["canonical_document_id"],
    )


def downgrade() -> None:
    op.drop_table("document_nodes")
    op.drop_table("canonical_documents")
    op.drop_table("source_files")
    op.drop_table("document_versions")
    op.drop_table("documents")
    op.drop_table("knowledge_bases")
