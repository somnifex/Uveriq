#!/usr/bin/env bash
set -euo pipefail

compose_file="${1:?compose file path is required}"
project="uveriq-dev"
compose=(docker compose --project-name "$project" --file "$compose_file" --profile tools)

cleanup() {
  "${compose[@]}" down --remove-orphans >/dev/null 2>&1 || true
}
trap cleanup EXIT

assert_baseline() {
  local revision metadata
  revision="$("${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -tAc \
    "select version_num from alembic_version")"
  metadata="$("${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -tAc \
    "select value from platform_metadata where key = 'schema_baseline'")"

  [[ "$revision" == "0013_model_registry" ]]
  [[ "$metadata" == "0001" ]]
}

assert_graph_schema() {
  if [[ "$("${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -tAc \
    "select count(*) from pg_extension where extname = 'age'")" != "1" ]]; then
    echo "Apache AGE extension is unavailable" >&2
    exit 1
  fi
  if [[ "$("${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -tAc \
    "select count(*) from ag_catalog.ag_graph where name = 'uveriq'")" != "1" ]]; then
    echo "Managed AGE graph is unavailable" >&2
    exit 1
  fi
  if [[ "$("${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -tAc \
    "select count(*) from information_schema.tables where table_schema = 'public' and table_name in ('entities', 'relationships', 'entity_evidence', 'relationship_evidence', 'graph_projection_generations', 'entity_mentions', 'entity_aliases')")" != "7" ]]; then
    echo "Evidence-linked graph tables are incomplete" >&2
    exit 1
  fi
}

assert_projection_evidence_schema() {
  "${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -v ON_ERROR_STOP=1 <<'SQL' >/dev/null
insert into ingestion_profiles (id, knowledge_base_id, name, version, strategy, configuration, configuration_sha256)
values ('00000000-0000-0000-0000-000000000030', '00000000-0000-0000-0000-000000000001', 'default', 1, 'fixed-token', '{"max_tokens": 8}', repeat('f', 64))
on conflict do nothing;

insert into chunk_projections (id, canonical_document_id, ingestion_profile_id, chunker_name, chunker_version, configuration_sha256)
values ('00000000-0000-0000-0000-000000000031', '00000000-0000-0000-0000-000000000005', '00000000-0000-0000-0000-000000000030', 'fixed-token', '1', repeat('f', 64))
on conflict do nothing;

insert into chunks (id, chunk_projection_id, ordinal, content, token_count)
values ('00000000-0000-0000-0000-000000000032', '00000000-0000-0000-0000-000000000031', 0, 'fixture', 1)
on conflict do nothing;

insert into chunk_spans (id, chunk_id, document_node_id, ordinal, start_char, end_char)
values ('00000000-0000-0000-0000-000000000033', '00000000-0000-0000-0000-000000000032', '00000000-0000-0000-0000-000000000006', 0, 0, 7)
on conflict do nothing;

insert into evidence (id, canonical_document_id, evidence_key_sha256, text, content_sha256)
values ('00000000-0000-0000-0000-000000000034', '00000000-0000-0000-0000-000000000005', repeat('1', 64), 'fixture', repeat('2', 64))
on conflict do nothing;

insert into evidence_spans (id, evidence_id, document_node_id, ordinal, start_char, end_char, source_location)
values ('00000000-0000-0000-0000-000000000035', '00000000-0000-0000-0000-000000000034', '00000000-0000-0000-0000-000000000006', 0, 0, 7, '{"page": 1}')
on conflict do nothing;
SQL

  if [[ "$("${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -tAc \
    "select count(*) from chunk_spans cs join chunks c on c.id = cs.chunk_id join chunk_projections p on p.id = c.chunk_projection_id join document_nodes n on n.id = cs.document_node_id where p.canonical_document_id = n.canonical_document_id")" != "1" ]]; then
    echo "Chunk projection does not resolve to its canonical node" >&2
    exit 1
  fi

  if [[ "$("${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -tAc \
    "select count(*) from evidence_spans es join evidence e on e.id = es.evidence_id join document_nodes n on n.id = es.document_node_id where e.canonical_document_id = n.canonical_document_id")" != "1" ]]; then
    echo "Evidence does not resolve to its canonical node" >&2
    exit 1
  fi

  if "${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -v ON_ERROR_STOP=1 -c \
    "insert into chunk_projections (id, canonical_document_id, ingestion_profile_id, chunker_name, chunker_version, configuration_sha256) values ('00000000-0000-0000-0000-000000000041', '00000000-0000-0000-0000-000000000005', '00000000-0000-0000-0000-000000000030', 'fixed-token', '1', repeat('f', 64))" >/dev/null 2>&1; then
    echo "A duplicate reproducible projection identity was accepted" >&2
    exit 1
  fi

  if "${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -v ON_ERROR_STOP=1 -c \
    "insert into evidence_spans (id, evidence_id, document_node_id, ordinal, start_char, end_char) values ('00000000-0000-0000-0000-000000000045', '00000000-0000-0000-0000-000000000034', '00000000-0000-0000-0000-000000000006', 1, 4, 4)" >/dev/null 2>&1; then
    echo "Evidence accepted an empty character range" >&2
    exit 1
  fi

  if "${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -v ON_ERROR_STOP=1 -c \
    "delete from canonical_documents where id = '00000000-0000-0000-0000-000000000005'" >/dev/null 2>&1; then
    echo "Canonical evidence support was deleted through a parent operation" >&2
    exit 1
  fi
}

assert_authoritative_schema() {
  "${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -v ON_ERROR_STOP=1 <<'SQL' >/dev/null
insert into knowledge_bases (id, tenant_id, slug, name)
values ('00000000-0000-0000-0000-000000000001', '10000000-0000-0000-0000-000000000001', 'integration', 'Integration')
on conflict do nothing;

insert into documents (id, knowledge_base_id, external_key, title)
values ('00000000-0000-0000-0000-000000000002', '00000000-0000-0000-0000-000000000001', 'fixture', 'Fixture')
on conflict do nothing;

insert into document_versions (id, document_id, version_number, source_checksum_sha256)
values ('00000000-0000-0000-0000-000000000003', '00000000-0000-0000-0000-000000000002', 1, repeat('a', 64))
on conflict do nothing;

insert into document_versions (id, document_id, version_number, source_checksum_sha256)
values ('00000000-0000-0000-0000-000000000020', '00000000-0000-0000-0000-000000000002', 2, repeat('e', 64))
on conflict do nothing;

insert into source_files (id, document_version_id, object_key, original_filename, media_type, byte_size, checksum_sha256)
values ('00000000-0000-0000-0000-000000000004', '00000000-0000-0000-0000-000000000003', 'sources/fixture.txt', 'fixture.txt', 'text/plain', 7, repeat('a', 64))
on conflict do nothing;

insert into canonical_documents (id, document_version_id, canonical_format, schema_version, parser_name, parser_version)
values ('00000000-0000-0000-0000-000000000005', '00000000-0000-0000-0000-000000000003', 'pi-canonical', '1', 'fixture', '1')
on conflict do nothing;

insert into document_nodes (id, canonical_document_id, ordinal, kind, content, source_location)
values ('00000000-0000-0000-0000-000000000006', '00000000-0000-0000-0000-000000000005', 0, 'paragraph', 'fixture', '{"page": 1}')
on conflict do nothing;
SQL

  if [[ "$("${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -tAc \
    "select count(*) from document_nodes n join canonical_documents c on c.id = n.canonical_document_id join document_versions v on v.id = c.document_version_id join documents d on d.id = v.document_id join knowledge_bases k on k.id = d.knowledge_base_id join source_files s on s.document_version_id = v.id")" != "1" ]]; then
    echo "Authoritative document relationships are incomplete" >&2
    exit 1
  fi

  if "${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -v ON_ERROR_STOP=1 -c \
    "insert into source_files (id, document_version_id, object_key, original_filename, media_type, byte_size, checksum_sha256) values ('00000000-0000-0000-0000-000000000014', '00000000-0000-0000-0000-000000000003', 'sources/duplicate.txt', 'duplicate.txt', 'text/plain', 1, repeat('b', 64))" >/dev/null 2>&1; then
    echo "A document version accepted more than one source file" >&2
    exit 1
  fi

  if "${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -v ON_ERROR_STOP=1 -c \
    "insert into document_nodes (id, canonical_document_id, ordinal, kind, content) values ('00000000-0000-0000-0000-000000000016', '00000000-0000-0000-0000-000000000005', -1, 'paragraph', 'invalid')" >/dev/null 2>&1; then
    echo "A canonical document accepted a negative node ordinal" >&2
    exit 1
  fi

  if "${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -v ON_ERROR_STOP=1 -c \
    "insert into document_versions (id, document_id, version_number, source_checksum_sha256) values ('00000000-0000-0000-0000-000000000013', '00000000-0000-0000-0000-000000000002', 0, repeat('c', 64))" >/dev/null 2>&1; then
    echo "A document accepted a nonpositive version number" >&2
    exit 1
  fi

  if "${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -v ON_ERROR_STOP=1 -c \
    "insert into document_versions (id, document_id, version_number, source_checksum_sha256) values ('00000000-0000-0000-0000-000000000023', '00000000-0000-0000-0000-000000000002', 3, 'INVALID')" >/dev/null 2>&1; then
    echo "A document version accepted an invalid SHA-256 digest" >&2
    exit 1
  fi

  if "${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -v ON_ERROR_STOP=1 -c \
    "insert into source_files (id, document_version_id, object_key, original_filename, media_type, byte_size, checksum_sha256) values ('00000000-0000-0000-0000-000000000024', '00000000-0000-0000-0000-000000000020', 'sources/negative.txt', 'negative.txt', 'text/plain', -1, repeat('d', 64))" >/dev/null 2>&1; then
    echo "A source file accepted a negative byte size" >&2
    exit 1
  fi
}

cleanup
"${compose[@]}" build migrate
"${compose[@]}" up -d --wait postgres
"${compose[@]}" run --rm migrate upgrade head
assert_baseline
assert_graph_schema
assert_authoritative_schema
assert_projection_evidence_schema

"${compose[@]}" run --rm migrate upgrade head
assert_baseline
assert_graph_schema
assert_authoritative_schema
assert_projection_evidence_schema

"${compose[@]}" down --remove-orphans >/dev/null
"${compose[@]}" up -d --wait postgres
if [[ "$("${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -tAc \
  "select to_regclass('public.platform_metadata') is null")" != "t" ]]; then
  echo "Database baseline survived disposable PostgreSQL restart" >&2
  exit 1
fi

"${compose[@]}" run --rm migrate upgrade head
assert_baseline
assert_graph_schema
assert_authoritative_schema
assert_projection_evidence_schema

"${compose[@]}" down --remove-orphans >/dev/null
if [[ -n "$(docker ps -a --filter "label=com.docker.compose.project=$project" --format '{{.ID}}')" ]]; then
  echo "uveriq-dev containers remain after migration test" >&2
  exit 1
fi
if [[ -n "$(docker volume ls --filter "label=com.docker.compose.project=$project" --format '{{.Name}}')" ]]; then
  echo "uveriq-dev created a named volume during migration test" >&2
  exit 1
fi

trap - EXIT
echo "Database migration integration check passed."
