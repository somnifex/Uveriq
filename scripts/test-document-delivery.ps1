$ErrorActionPreference = "Stop"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$composePath = Join-Path $repositoryRoot "infra/docker-compose.dev.yml"
$composeWslPath = (& wsl.exe -- wslpath -a $composePath).Trim()
if ($LASTEXITCODE -ne 0 -or -not $composeWslPath) {
    throw "Unable to resolve the document delivery test path in WSL."
}

function Invoke-Compose {
    & wsl.exe -- docker compose --project-name pi-rag-dev --file $composeWslPath --profile tools @args
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose command failed."
    }
}

$names = @(
    "DATABASE_URL",
    "OPENSEARCH_URL",
    "INTERNAL_DELIVERY_URL",
    "INTERNAL_SERVICE_TOKEN"
)
$previous = @{}
foreach ($name in $names) {
    $previous[$name] = [Environment]::GetEnvironmentVariable($name, "Process")
}

try {
    Invoke-Compose down --remove-orphans
    Invoke-Compose build migrate delivery-api
    Invoke-Compose up -d --wait postgres opensearch object-storage
    Invoke-Compose run --rm migrate upgrade head
    Invoke-Compose up -d delivery-api

    $deadline = [DateTime]::UtcNow.AddSeconds(45)
    do {
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:18080/health" -TimeoutSec 2
        }
        catch {
            $health = $null
            Start-Sleep -Milliseconds 500
        }
    } until (($health -and $health.status -eq "ready") -or [DateTime]::UtcNow -ge $deadline)
    if (-not $health -or $health.status -ne "ready") {
        throw "Internal document delivery service did not become ready."
    }

    $env:DATABASE_URL = "postgresql://pi_rag:pi_rag_dev_only@127.0.0.1:55432/pi_rag"
    $env:OPENSEARCH_URL = "http://127.0.0.1:19200"
    $env:INTERNAL_DELIVERY_URL = "http://127.0.0.1:18080"
    $env:INTERNAL_SERVICE_TOKEN = "pi_rag_internal_dev_only"
    & (Join-Path $PSScriptRoot "pnpm.ps1") test:document-delivery:integration
    if ($LASTEXITCODE -ne 0) {
        throw "Document delivery integration check failed."
    }
}
finally {
    foreach ($name in $names) {
        if ($null -eq $previous[$name]) {
            Remove-Item "Env:$name" -ErrorAction SilentlyContinue
        }
        else {
            Set-Item "Env:$name" $previous[$name]
        }
    }
    Invoke-Compose down --remove-orphans
}

$containers = (& wsl.exe -- docker ps -a --filter "label=com.docker.compose.project=pi-rag-dev" --format "{{.ID}}")
$volumes = (& wsl.exe -- docker volume ls --filter "label=com.docker.compose.project=pi-rag-dev" --format "{{.Name}}")
if ($containers -or $volumes) {
    throw "Project Docker resources remain after the document delivery integration check."
}
