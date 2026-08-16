$ErrorActionPreference = "Stop"

if ($args.Count -eq 0) {
    throw "Provide a Docker Compose command such as config, up, ps, or down."
}

$repositoryRoot = Split-Path -Parent $PSScriptRoot
$composePath = Join-Path $repositoryRoot "infra/docker-compose.dev.yml"
$composeWslPath = (& wsl.exe -- wslpath -a $composePath).Trim()
if ($LASTEXITCODE -ne 0 -or -not $composeWslPath) {
    throw "Unable to resolve the project Compose file in WSL."
}

& wsl.exe -- docker compose --project-name pi-rag-dev --file $composeWslPath @args
exit $LASTEXITCODE
