#!/usr/bin/env bash
set -euo pipefail

compose_file="${1:?compose file path is required}"
project="pi-rag-dev"
compose=(docker compose --project-name "$project" --file "$compose_file" --profile tools)

cleanup() {
  "${compose[@]}" down --remove-orphans >/dev/null 2>&1 || true
}
trap cleanup EXIT

cleanup
"${compose[@]}" build migrate python-tool
"${compose[@]}" up -d --wait postgres object-storage
"${compose[@]}" run --rm migrate upgrade head
"${compose[@]}" run --rm python-tool python -m pi_rag.chunking_integration_check

"${compose[@]}" down --remove-orphans >/dev/null
if [[ -n "$(docker ps -a --filter "label=com.docker.compose.project=$project" --format '{{.ID}}')" ]]; then
  echo "pi-rag-dev containers remain after fixed-token projection test" >&2
  exit 1
fi
if [[ -n "$(docker volume ls --filter "label=com.docker.compose.project=$project" --format '{{.Name}}')" ]]; then
  echo "pi-rag-dev created a named volume during fixed-token projection test" >&2
  exit 1
fi

trap - EXIT
