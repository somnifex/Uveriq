$ErrorActionPreference = "Stop"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repositoryRoot

if (-not (Test-Path -LiteralPath ".env" -PathType Leaf)) {
    Write-Output "Live providers: not verified (no .env)."
    exit 0
}

$required = @(
    "EMBEDDING_BASE_URL",
    "EMBEDDING_API_KEY",
    "EMBEDDING_MODEL",
    "EMBEDDING_MODEL_VERSION",
    "EMBEDDING_DIMENSIONS",
    "RERANK_BASE_URL",
    "RERANK_API_KEY",
    "RERANK_MODEL"
)

# Load root .env into the process environment without printing any value.
Get-Content -LiteralPath ".env" | ForEach-Object {
    if ($_ -match '^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$') {
        [Environment]::SetEnvironmentVariable($matches[1], $matches[2].Trim('"'), "Process")
    }
}

$missing = @($required | Where-Object { -not [Environment]::GetEnvironmentVariable($_, "Process") })
if ($missing.Count -gt 0) {
    Write-Output "Live providers: not verified (missing configuration)."
    exit 0
}

& uv run --frozen python -m uveriq.live_provider_check
exit $LASTEXITCODE
