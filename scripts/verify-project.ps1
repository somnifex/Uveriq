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
        "test-migrations.ps1",
        "test-publication.ps1",
        "test-vector-hybrid.ps1",
        "test-knowledge-vfs.ps1",
        "test-graph-retrieval.ps1",
        "test-evaluation.ps1"
    )) {
        & (Join-Path $PSScriptRoot $script)
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
}

Write-Output "Project verification passed."
