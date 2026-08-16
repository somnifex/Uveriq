param(
    [switch]$Integration
)

$ErrorActionPreference = "Stop"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repositoryRoot

& "$PSScriptRoot\validate-repository.ps1"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& uv run --frozen pytest
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

foreach ($command in @("lint", "typecheck", "test", "build")) {
    & "$PSScriptRoot\pnpm.ps1" $command
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

if ($Integration) {
    foreach ($script in @(
        "test-infra.ps1",
        "test-migrations.ps1",
        "test-platform-health.ps1",
        "test-source-retention.ps1",
        "test-canonicalization.ps1",
        "test-docling-formats.ps1",
        "test-ingestion-jobs.ps1",
        "test-fixed-token-projection.ps1",
        "test-structure-profiles.ps1",
        "test-parent-child-preview.ps1",
        "test-bm25.ps1",
        "test-publication.ps1",
        "test-vector-hybrid.ps1",
        "test-evidence-citations.ps1"
    )) {
        & (Join-Path $PSScriptRoot $script)
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
}

Write-Output "Phase 0 verification passed."
