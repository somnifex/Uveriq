$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "test-search-delivery.ps1")
if ($LASTEXITCODE -ne 0) {
    throw "Evaluation integration check failed."
}
$reportPath = Join-Path (Split-Path -Parent $PSScriptRoot) ".runtime/test/evaluation-report.json"
if (-not (Test-Path -LiteralPath $reportPath)) {
    throw "Evaluation report was not produced."
}
$report = Get-Content -LiteralPath $reportPath -Raw | ConvertFrom-Json
if (-not $report.passed) {
    throw "Evaluation quality gate did not pass."
}
