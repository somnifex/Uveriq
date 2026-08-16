$ErrorActionPreference = "Stop"

$repositoryRoot = Split-Path -Parent $PSScriptRoot
$nodeRoot = Join-Path $repositoryRoot ".runtime/toolchains/node-v24.18.1-win-x64"
$nodeExecutable = Join-Path $nodeRoot "node.exe"

if (-not (Test-Path -LiteralPath $nodeExecutable)) {
    throw "Repository-local Node is missing. Run scripts/bootstrap-node.ps1 first."
}

$env:COREPACK_HOME = Join-Path $repositoryRoot ".runtime/corepack"
$env:PATH = "$nodeRoot;$env:PATH"
& (Join-Path $nodeRoot "corepack.cmd") pnpm @args
exit $LASTEXITCODE
