#!/usr/bin/env bash
set -euo pipefail

compose_file="${1:?compose file path is required}"
project="uveriq-dev"
compose=(docker compose --project-name "$project" --file "$compose_file")

cleanup() {
  "${compose[@]}" down --remove-orphans >/dev/null 2>&1 || true
}
trap cleanup EXIT

assert_no_project_resources() {
  if [[ -n "$(docker ps -a --filter "label=com.docker.compose.project=$project" --format '{{.ID}}')" ]]; then
    echo "uveriq-dev containers remain after down" >&2
    exit 1
  fi
  if [[ -n "$(docker volume ls --filter "label=com.docker.compose.project=$project" --format '{{.Name}}')" ]]; then
    echo "uveriq-dev created a named volume" >&2
    exit 1
  fi
}

assert_services() {
  "${compose[@]}" up -d --wait
  local services
  services="$("${compose[@]}" ps --status running --services | sort)"
  if [[ "$services" != $'object-storage\nopensearch\npostgres' ]]; then
    echo "not all uveriq-dev services are running" >&2
    exit 1
  fi

  [[ "$("${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -tAc 'select 1')" == "1" ]]
  "${compose[@]}" exec -T opensearch curl --fail --silent \
    'http://localhost:9200/_cluster/health?wait_for_status=yellow' >/dev/null
  "${compose[@]}" exec -T object-storage wget --quiet --spider http://localhost:8333/

  if [[ -n "$(docker volume ls --filter "label=com.docker.compose.project=$project" --format '{{.Name}}')" ]]; then
    echo "uveriq-dev created a named volume" >&2
    exit 1
  fi
}

cleanup
assert_no_project_resources
assert_services
"${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -v ON_ERROR_STOP=1 \
  -c 'create table ephemeral_probe (id integer primary key);' >/dev/null
"${compose[@]}" down --remove-orphans >/dev/null
assert_no_project_resources

assert_services
if [[ "$("${compose[@]}" exec -T postgres psql -U uveriq -d uveriq -tAc \
  "select to_regclass('public.ephemeral_probe') is null")" != "t" ]]; then
  echo "PostgreSQL tmpfs data survived a scoped down" >&2
  exit 1
fi

"${compose[@]}" down --remove-orphans >/dev/null
assert_no_project_resources
trap - EXIT
echo "Disposable infrastructure integration check passed."
