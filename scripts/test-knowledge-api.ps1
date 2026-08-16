$ErrorActionPreference = "Stop"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$composePath = Join-Path $repositoryRoot "infra/docker-compose.dev.yml"
$composeWslPath = (& wsl.exe -- wslpath -a $composePath).Trim()
if ($LASTEXITCODE -ne 0 -or -not $composeWslPath) {
    throw "Unable to resolve the knowledge API test path in WSL."
}

function Invoke-Compose {
    & wsl.exe -- docker compose --project-name pi-rag-dev --file $composeWslPath --profile tools @args
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose command failed."
    }
}

$priorDatabaseUrl = $env:DATABASE_URL
$priorToken = $env:CONTROL_PLANE_API_TOKEN
$priorTenant = $env:CONTROL_PLANE_TENANT_ID
try {
    Invoke-Compose down --remove-orphans
    Invoke-Compose build migrate
    Invoke-Compose up -d --wait postgres
    Invoke-Compose run --rm migrate upgrade head
    $env:DATABASE_URL = "postgresql://pi_rag:pi_rag_dev_only@127.0.0.1:55432/pi_rag"
    $env:CONTROL_PLANE_API_TOKEN = "synthetic-integration-workspace-key"
    $env:CONTROL_PLANE_TENANT_ID = "10000000-0000-4000-8000-000000001701"
    & (Join-Path $PSScriptRoot "pnpm.ps1") test:knowledge-api:integration
    if ($LASTEXITCODE -ne 0) {
        throw "Authenticated knowledge API integration check failed."
    }
}
finally {
    foreach ($entry in @(
        @{ Name = "DATABASE_URL"; Value = $priorDatabaseUrl },
        @{ Name = "CONTROL_PLANE_API_TOKEN"; Value = $priorToken },
        @{ Name = "CONTROL_PLANE_TENANT_ID"; Value = $priorTenant }
    )) {
        if ($null -eq $entry.Value) {
            Remove-Item "Env:$($entry.Name)" -ErrorAction SilentlyContinue
        }
        else {
            Set-Item "Env:$($entry.Name)" $entry.Value
        }
    }
    Invoke-Compose down --remove-orphans
}

$containers = (& wsl.exe -- docker ps -a --filter "label=com.docker.compose.project=pi-rag-dev" --format "{{.ID}}")
$volumes = (& wsl.exe -- docker volume ls --filter "label=com.docker.compose.project=pi-rag-dev" --format "{{.Name}}")
if ($containers -or $volumes) {
    throw "Project Docker resources remain after the knowledge API integration check."
}
