$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repoRoot

$requiredFiles = @(
    "AGENTS.md",
    ".gitignore",
    ".env.example",
    "README.md",
    "docs/development/ROADMAP.md",
    "docs/development/STATUS.md",
    "docs/work-items/TEMPLATE.md"
)

$missing = $requiredFiles | Where-Object { -not (Test-Path -LiteralPath $_ -PathType Leaf) }
if ($missing) {
    throw "Missing required repository files: $($missing -join ', ')"
}

$gitRootOutput = & git -c "safe.directory=$repoRoot" rev-parse --show-toplevel 2>$null
if ($LASTEXITCODE -ne 0 -or -not $gitRootOutput) {
    throw "Git is not initialized for this repository."
}
$gitRoot = ($gitRootOutput | Select-Object -First 1).Trim()

if ([IO.Path]::GetFullPath($gitRoot) -ne [IO.Path]::GetFullPath($repoRoot)) {
    throw "Git root does not match the project root."
}

$ignoredPaths = @(".env", ".venv/placeholder", ".runtime/placeholder", "node_modules/placeholder")
foreach ($path in $ignoredPaths) {
    & git -c "safe.directory=$repoRoot" check-ignore --quiet -- $path
    if ($LASTEXITCODE -ne 0) {
        throw "Expected ignored path is not covered: $path"
    }
}

$providerKeys = @(
    "EMBEDDING_BASE_URL", "EMBEDDING_API_KEY", "EMBEDDING_MODEL",
    "EMBEDDING_MODEL_VERSION", "EMBEDDING_DIMENSIONS",
    "RERANK_BASE_URL", "RERANK_API_KEY", "RERANK_MODEL",
    "LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL",
    "VISION_BASE_URL", "VISION_API_KEY", "VISION_MODEL"
)
$exampleLines = Get-Content -LiteralPath ".env.example"
foreach ($key in $providerKeys) {
    $matches = @($exampleLines | Where-Object { $_ -match "^$([regex]::Escape($key))=(.*)$" })
    if ($matches.Count -ne 1) {
        throw ".env.example must declare $key exactly once."
    }
    if ($matches[0] -notmatch "^$([regex]::Escape($key))=$") {
        throw ".env.example must leave $key empty."
    }
}

Write-Output "Repository baseline validation passed."
