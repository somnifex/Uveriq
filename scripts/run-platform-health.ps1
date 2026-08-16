$ErrorActionPreference = "Stop"

$repositoryRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repositoryRoot

$env:DATABASE_URL = "postgresql://pi_rag:pi_rag_dev_only@127.0.0.1:55432/pi_rag"
$env:OPENSEARCH_URL = "http://127.0.0.1:19200"
$env:OBJECT_STORAGE_ENDPOINT = "http://127.0.0.1:18333"
$env:OBJECT_STORAGE_ACCESS_KEY = "integration-test"
$env:OBJECT_STORAGE_SECRET_KEY = "integration-test"
$env:OBJECT_STORAGE_BUCKET = "pi-rag-documents"
$env:EMBEDDING_BASE_URL = "https://models.invalid/embedding"
$env:EMBEDDING_API_KEY = "integration-test"
$env:EMBEDDING_MODEL = "integration-test"
$env:RERANK_BASE_URL = "https://models.invalid/rerank"
$env:RERANK_API_KEY = "integration-test"
$env:RERANK_MODEL = "integration-test"
$env:LLM_BASE_URL = "https://models.invalid/llm"
$env:LLM_API_KEY = "integration-test"
$env:LLM_MODEL = "integration-test"

& "$PSScriptRoot\pnpm.ps1" --filter @pi-rag/control-plane health
exit $LASTEXITCODE
