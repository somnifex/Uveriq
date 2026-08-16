$ErrorActionPreference = "Stop"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$composePath = Join-Path $repositoryRoot "infra/docker-compose.dev.yml"
$composeWslPath = (& wsl.exe -- wslpath -a $composePath).Trim()
if ($LASTEXITCODE -ne 0 -or -not $composeWslPath) {
    throw "Unable to resolve the Knowledge VFS test path in WSL."
}

function Invoke-Compose {
    & wsl.exe -- docker compose --project-name pi-rag-dev --file $composeWslPath --profile tools @args
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose command failed."
    }
}

$priorDatabaseUrl = $env:DATABASE_URL
try {
    Invoke-Compose down --remove-orphans
    Invoke-Compose build migrate
    Invoke-Compose up -d --wait postgres
    Invoke-Compose run --rm migrate upgrade head
    $env:DATABASE_URL = "postgresql://pi_rag:pi_rag_dev_only@127.0.0.1:55432/pi_rag"
    & (Join-Path $PSScriptRoot "pnpm.ps1") test:knowledge-vfs:integration
    if ($LASTEXITCODE -ne 0) {
        throw "Knowledge VFS integration check failed."
    }
}
finally {
    if ($null -eq $priorDatabaseUrl) {
        Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    }
    else {
        $env:DATABASE_URL = $priorDatabaseUrl
    }
    Invoke-Compose down --remove-orphans
}

$containers = (& wsl.exe -- docker ps -a --filter "label=com.docker.compose.project=pi-rag-dev" --format "{{.ID}}")
$volumes = (& wsl.exe -- docker volume ls --filter "label=com.docker.compose.project=pi-rag-dev" --format "{{.Name}}")
if ($containers -or $volumes) {
    throw "Project Docker resources remain after the Knowledge VFS integration check."
}
