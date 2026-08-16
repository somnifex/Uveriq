$ErrorActionPreference = "Stop"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repositoryRoot

$env:PYTHONPATH = (Join-Path $repositoryRoot "src")
& uv run --frozen python -m pi_rag.supply_chain_check
exit $LASTEXITCODE
