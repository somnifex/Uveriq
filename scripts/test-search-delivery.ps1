$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "test-document-delivery.ps1")
if ($LASTEXITCODE -ne 0) {
    throw "Search delivery integration check failed."
}
