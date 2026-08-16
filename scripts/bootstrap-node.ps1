$ErrorActionPreference = "Stop"

$nodeVersion = "24.18.1"
$archiveName = "node-v$nodeVersion-win-x64.zip"
$expectedSha256 = "ec56b84a7551893ab2324ebdfdc4ab974a63b4781162600b68a1293cc3e53765"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$runtimeRoot = Join-Path $repositoryRoot ".runtime"
$archivePath = Join-Path $runtimeRoot "tmp/$archiveName"
$toolchainRoot = Join-Path $runtimeRoot "toolchains"
$nodeRoot = Join-Path $toolchainRoot "node-v$nodeVersion-win-x64"

if (Test-Path -LiteralPath (Join-Path $nodeRoot "node.exe")) {
    Write-Output "Node v$nodeVersion is available under .runtime/toolchains."
    exit 0
}

New-Item -ItemType Directory -Force -Path (Split-Path -Parent $archivePath), $toolchainRoot | Out-Null
Invoke-WebRequest -Uri "https://nodejs.org/dist/v$nodeVersion/$archiveName" -OutFile $archivePath

$actualSha256 = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actualSha256 -ne $expectedSha256) {
    throw "Node archive checksum mismatch."
}

Expand-Archive -LiteralPath $archivePath -DestinationPath $toolchainRoot
Write-Output "Node v$nodeVersion installed under .runtime/toolchains."
