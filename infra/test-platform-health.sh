#!/usr/bin/env bash
set -euo pipefail

compose_file="${1:?compose file path is required}"
windows_runner="${2:?Windows health runner path is required}"
project="pi-rag-dev"
compose=(docker compose --project-name "$project" --file "$compose_file")

cleanup() {
  "${compose[@]}" down --remove-orphans >/dev/null 2>&1 || true
}
trap cleanup EXIT

cleanup
"${compose[@]}" up -d --wait
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$windows_runner"

"${compose[@]}" down --remove-orphans >/dev/null
if [[ -n "$(docker ps -a --filter "label=com.docker.compose.project=$project" --format '{{.ID}}')" ]]; then
  echo "pi-rag-dev containers remain after platform health test" >&2
  exit 1
fi

trap - EXIT
echo "Platform health integration check passed."
