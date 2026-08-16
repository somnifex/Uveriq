"""Create evidence-linked graph records and the AGE projection.

Revision ID: 0009_evidence_linked_graph
Revises: 0008_embedding_records
Create Date: 2026-08-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_evidence_linked_graph"
down_revision: str | None = "0008_embedding_records"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def timestamp_column() -> sa.Column[object]:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.text("CURRENT_TIMESTAMP"),
    )


def processor_columns() -> tuple[sa.Column[object], ...]:
    return (
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("model_version", sa.Text(), nullable=False),
        sa.Column("configuration_sha256", sa.String(length=64), nullable=False),
        sa.Column("identity_sha256", sa.String(length=64), nullable=False),
    )


def processor_constraints(prefix: str) -> tuple[sa.CheckConstraint, ...]:
    return (
        sa.CheckConstraint("provider <> ''", name=f"ck_{prefix}_provider_nonempty"),
        sa.CheckConstraint("model <> ''", name=f"ck_{prefix}_model_nonempty"),
        sa.CheckConstraint("model_version <> ''", name=f"ck_{prefix}_version_nonempty"),
        sa.CheckConstraint(
            "configuration_sha256 ~ '^[0-9a-f]{64}$'", name=f"ck_{prefix}_configuration_sha256"
        ),
        sa.CheckConstraint(
            "identity_sha256 ~ '^[0-9a-f]{64}$'", name=f"ck_{prefix}_identity_sha256"
        ),
    )


def upgrade() -> None:
    op.execute("create extension if not exists age")
    op.execute("load 'age'")
    op.execute('set search_path = ag_catalog, "$user", public')
    op.execute(
        """
        do $$
        begin
          if not exists (select 1 from ag_catalog.ag_graph where name = 'pi_rag') then
            perform ag_catalog.create_graph('pi_rag');
          end if;
        end
        $$
        """
    )
    op.execute('set search_path = public, "$user"')
    op.create_table(
        "entities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("knowledge_base_id", sa.Uuid(), nullable=False),
        sa.Column("canonical_name", sa.Text(), nullable=False),
        sa.Column("normalized_name", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        *processor_columns(),
        sa.Column("confidence", sa.Float(), nullable=False),
        timestamp_column(),
        sa.CheckConstraint("canonical_name <> ''", name="ck_entities_name_nonempty"),
        sa.CheckConstraint("normalized_name <> ''", name="ck_entities_normalized_nonempty"),
        sa.CheckConstraint("entity_type <> ''", name="ck_entities_type_nonempty"),
        sa.CheckConstraint("confidence >= 0 and confidence <= 1", name="ck_entities_confidence"),
        *processor_constraints("entities"),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"], ["knowledge_bases.id"],
            name="fk_entities_knowledge_base", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "knowledge_base_id", name="uq_entities_id_knowledge_base"),
        sa.UniqueConstraint(
            "knowledge_base_id", "identity_sha256", name="uq_entities_retry_identity"
        ),
    )
    op.create_index(
        "ix_entities_knowledge_base_normalized",
        "entities",
        ["knowledge_base_id", "normalized_name"],
    )
    op.create_table(
        "relationships",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("knowledge_base_id", sa.Uuid(), nullable=False),
        sa.Column("source_entity_id", sa.Uuid(), nullable=False),
        sa.Column("target_entity_id", sa.Uuid(), nullable=False),
        sa.Column("predicate", sa.Text(), nullable=False),
        *processor_columns(),
        sa.Column("confidence", sa.Float(), nullable=False),
        timestamp_column(),
        sa.CheckConstraint("predicate <> ''", name="ck_relationships_predicate_nonempty"),
        sa.CheckConstraint(
            "confidence >= 0 and confidence <= 1", name="ck_relationships_confidence"
        ),
        *processor_constraints("relationships"),
        sa.ForeignKeyConstraint(
            ["source_entity_id", "knowledge_base_id"],
            ["entities.id", "entities.knowledge_base_id"],
            name="fk_relationships_source_entity", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_entity_id", "knowledge_base_id"],
            ["entities.id", "entities.knowledge_base_id"],
            name="fk_relationships_target_entity", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "knowledge_base_id", name="uq_relationships_id_knowledge_base"),
        sa.UniqueConstraint(
            "knowledge_base_id", "identity_sha256", name="uq_relationships_retry_identity"
        ),
    )
    op.create_index(
        "ix_relationships_source_entity", "relationships", ["source_entity_id"]
    )
    op.create_index(
        "ix_relationships_target_entity", "relationships", ["target_entity_id"]
    )
    op.create_table(
        "entity_evidence",
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["entity_id"], ["entities.id"], name="fk_entity_evidence_entity", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"], ["evidence.id"], name="fk_entity_evidence_evidence", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("entity_id", "evidence_id"),
    )
    op.create_table(
        "relationship_evidence",
        sa.Column("relationship_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["relationship_id"], ["relationships.id"],
            name="fk_relationship_evidence_relationship", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"], ["evidence.id"],
            name="fk_relationship_evidence_evidence", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("relationship_id", "evidence_id"),
    )
    op.create_table(
        "graph_projection_generations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("knowledge_base_id", sa.Uuid(), nullable=False),
        sa.Column("backend", sa.Text(), nullable=False),
        sa.Column("schema_version", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'building'")),
        sa.Column("item_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_error_code", sa.Text(), nullable=True),
        timestamp_column(),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("backend <> ''", name="ck_graph_generations_backend_nonempty"),
        sa.CheckConstraint("schema_version <> ''", name="ck_graph_generations_schema_nonempty"),
        sa.CheckConstraint(
            "status in ('building', 'ready', 'failed')", name="ck_graph_generations_status"
        ),
        sa.CheckConstraint("item_count >= 0", name="ck_graph_generations_count_nonnegative"),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"], ["knowledge_bases.id"],
            name="fk_graph_generations_knowledge_base", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "knowledge_base_id", "backend", "schema_version",
            name="uq_graph_generations_identity",
        ),
    )


def downgrade() -> None:
    op.drop_table("graph_projection_generations")
    op.drop_table("relationship_evidence")
    op.drop_table("entity_evidence")
    op.drop_table("relationships")
    op.drop_table("entities")
    op.execute(
        "select ag_catalog.drop_graph('pi_rag', true) "
        "where exists (select 1 from ag_catalog.ag_graph where name = 'pi_rag')"
    )
    op.execute("drop extension if exists age")
