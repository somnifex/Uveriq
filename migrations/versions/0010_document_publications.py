"""Add version-scoped index builds and document publication state.

Revision ID: 0010_document_publications
Revises: 0009_evidence_linked_graph
Create Date: 2026-08-15
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_document_publications"
down_revision: str | None = "0009_evidence_linked_graph"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def timestamp_column(name: str) -> sa.Column[object]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.text("CURRENT_TIMESTAMP"),
    )


def publication_constraints(prefix: str) -> tuple[sa.Constraint, ...]:
    return (
        sa.CheckConstraint("revision > 0", name=f"ck_{prefix}_revision_positive"),
        sa.ForeignKeyConstraint(
            ["document_id", "document_version_id"],
            ["document_versions.document_id", "document_versions.id"],
            name=f"fk_{prefix}_document_version",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["document_version_id", "lexical_generation_id"],
            ["index_generations.document_version_id", "index_generations.id"],
            name=f"fk_{prefix}_lexical_generation",
            ondelete="RESTRICT",
        ),
    )


def upgrade() -> None:
    op.add_column(
        "index_generations",
        sa.Column("document_version_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "index_generations",
        sa.Column("build_key", sa.Text(), nullable=True),
    )
    op.execute(
        """
        update index_generations g
        set document_version_id = c.document_version_id,
            build_key = g.id::text
        from chunk_projections p
        join canonical_documents c on c.id = p.canonical_document_id
        where p.id = g.chunk_projection_id
        """
    )
    op.alter_column("index_generations", "document_version_id", nullable=False)
    op.alter_column("index_generations", "build_key", nullable=False)
    op.create_check_constraint(
        "ck_index_generations_build_key_nonempty",
        "index_generations",
        "build_key <> ''",
    )
    op.create_foreign_key(
        "fk_index_generations_document_version",
        "index_generations",
        "document_versions",
        ["document_version_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.drop_constraint(
        "uq_index_generations_identity",
        "index_generations",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_index_generations_build_identity",
        "index_generations",
        ["chunk_projection_id", "backend", "schema_version", "build_key"],
    )
    op.create_unique_constraint(
        "uq_index_generations_document_version_id",
        "index_generations",
        ["document_version_id", "id"],
    )
    op.create_unique_constraint(
        "uq_document_versions_document_id",
        "document_versions",
        ["document_id", "id"],
    )

    op.create_table(
        "document_publications",
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("lexical_generation_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        timestamp_column("created_at"),
        timestamp_column("updated_at"),
        *publication_constraints("document_publications"),
        sa.PrimaryKeyConstraint("document_id"),
    )
    op.create_table(
        "document_publication_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("lexical_generation_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        timestamp_column("created_at"),
        sa.CheckConstraint(
            "action in ('publish', 'rollback')",
            name="ck_document_publication_history_action",
        ),
        *publication_constraints("document_publication_history"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "document_id",
            "revision",
            name="uq_document_publication_history_document_revision",
        ),
    )
    op.execute(
        """
        create function reject_document_publication_history_mutation()
        returns trigger
        language plpgsql
        as $$
        begin
          raise exception 'document publication history is append-only'
            using errcode = '55000';
        end
        $$
        """
    )
    op.execute(
        """
        create trigger document_publication_history_append_only
        before update or delete on document_publication_history
        for each row execute function reject_document_publication_history_mutation()
        """
    )

    op.execute(
        """
        with ranked as (
          select d.id as document_id,
                 v.id as document_version_id,
                 g.id as lexical_generation_id,
                 row_number() over (
                   partition by d.id
                   order by v.version_number desc,
                            g.updated_at desc,
                            g.created_at desc,
                            g.id desc
                 ) as position
          from documents d
          join document_versions v on v.document_id = d.id
          join canonical_documents c on c.document_version_id = v.id
          join chunk_projections p on p.canonical_document_id = c.id
          join index_generations g on g.chunk_projection_id = p.id
          where v.status = 'ready'
            and g.status = 'ready'
            and g.backend = 'opensearch-bm25'
        )
        insert into document_publications
            (document_id, document_version_id, lexical_generation_id, revision)
        select document_id, document_version_id, lexical_generation_id, 1
        from ranked
        where position = 1
        """
    )
    op.execute(
        """
        insert into document_publication_history
            (id, document_id, document_version_id, lexical_generation_id,
             revision, action, created_at)
        select md5(document_id::text || ':' || revision::text)::uuid,
               document_id, document_version_id, lexical_generation_id,
               revision, 'publish', created_at
        from document_publications
        """
    )


def downgrade() -> None:
    op.drop_table("document_publication_history")
    op.execute("drop function reject_document_publication_history_mutation()")
    op.drop_table("document_publications")

    op.execute(
        """
        with ranked as (
          select id,
                 row_number() over (
                   partition by chunk_projection_id, backend, schema_version
                   order by case status
                              when 'ready' then 0
                              when 'building' then 1
                              else 2
                            end,
                            updated_at desc,
                            created_at desc,
                            id desc
                 ) as position
          from index_generations
        )
        delete from index_generations g
        using ranked
        where g.id = ranked.id and ranked.position > 1
        """
    )
    op.drop_constraint(
        "uq_index_generations_build_identity",
        "index_generations",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_index_generations_identity",
        "index_generations",
        ["chunk_projection_id", "backend", "schema_version"],
    )
    op.drop_constraint(
        "uq_document_versions_document_id",
        "document_versions",
        type_="unique",
    )
    op.drop_constraint(
        "uq_index_generations_document_version_id",
        "index_generations",
        type_="unique",
    )
    op.drop_constraint(
        "fk_index_generations_document_version",
        "index_generations",
        type_="foreignkey",
    )
    op.drop_constraint(
        "ck_index_generations_build_key_nonempty",
        "index_generations",
        type_="check",
    )
    op.drop_column("index_generations", "build_key")
    op.drop_column("index_generations", "document_version_id")
