#!/usr/bin/env bash
set -euo pipefail
compose_file="${1:?compose file path is required}"
project="uveriq-dev"
compose=(docker compose --project-name "$project" --file "$compose_file" --profile tools)
cleanup() { "${compose[@]}" down --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT
cleanup
"${compose[@]}" build migrate python-tool
"${compose[@]}" up -d --wait postgres
"${compose[@]}" run --rm migrate upgrade head
"${compose[@]}" run --rm python-tool python -m uveriq.graph_integration_check
"${compose[@]}" run --rm python-tool python -m uveriq.graph_extraction_integration_check
"${compose[@]}" down --remove-orphans >/dev/null
[[ -z "$(docker ps -a --filter "label=com.docker.compose.project=$project" --format '{{.ID}}')" ]]
[[ -z "$(docker volume ls --filter "label=com.docker.compose.project=$project" --format '{{.Name}}')" ]]
trap - EXIT
