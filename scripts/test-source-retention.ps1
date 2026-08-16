$ErrorActionPreference = "Stop"

$repositoryRoot = Split-Path -Parent $PSScriptRoot
$composePath = Join-Path $repositoryRoot "infra/docker-compose.dev.yml"
$testScriptPath = Join-Path $repositoryRoot "infra/test-source-retention.sh"
$composeWslPath = (& wsl.exe -- wslpath -a $composePath).Trim()
$testScriptWslPath = (& wsl.exe -- wslpath -a $testScriptPath).Trim()

if ($LASTEXITCODE -ne 0 -or -not $composeWslPath -or -not $testScriptWslPath) {
    throw "Unable to resolve source retention test paths in WSL."
}

& wsl.exe -- bash $testScriptWslPath $composeWslPath
exit $LASTEXITCODE
