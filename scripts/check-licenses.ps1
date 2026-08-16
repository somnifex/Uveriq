$ErrorActionPreference = "Stop"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repositoryRoot

# The license gate reuses the SBOM generation step; it exits non-zero when a
# forbidden license (AGPL/SSPL/BSL/Elastic) is present. LGPL/CC-BY packages
# are surfaced for legal review without failing the gate.
& (Join-Path $PSScriptRoot "generate-sbom.ps1")
exit $LASTEXITCODE
