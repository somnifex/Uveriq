# Local Development Infrastructure

All services use the fixed `pi-rag-dev` Compose project. Development infrastructure is test-only: PostgreSQL, OpenSearch, and object-storage data live in container `tmpfs` mounts and are discarded by `down`. Default host ports are PostgreSQL `55432`, OpenSearch `19200`, and S3 `18333`; optional overrides are read from the ignored root `.env`.

Run from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/infra.ps1 config
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/infra.ps1 up -d --wait
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/infra.ps1 ps
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/infra.ps1 down
```

`down` is always scoped to `pi-rag-dev`. It removes this project's containers and network, including all temporary service data. No Docker named volumes are created. Do not use global Docker prune commands.

Run the complete disposable-infrastructure integration check in one WSL session:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-infra.ps1
```

Database revisions use Alembic from the root `uv` lock. Apply the current schema to the disposable PostgreSQL service with the migration tool profile:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/infra.ps1 --profile tools up -d --wait postgres
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/infra.ps1 --profile tools run --rm migrate upgrade head
```

Run the empty-database and repeatability integration check with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-migrations.ps1
```

Integration migrations run only against the explicitly declared `postgres` service and database name. The migration container uses its pre-synchronized locked environment and does not install packages at runtime.

Run the control-plane health probe against all three real services with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-platform-health.ps1
```

The probe has bounded dependency timeouts and reports only stable status codes; it does not call configured model providers or expose connection details.

Run the idempotent source-retention path against disposable PostgreSQL and SeaweedFS with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-source-retention.ps1
```

This check writes only synthetic bytes to the disposable project bucket, verifies retry/version behavior, and removes the scoped services afterward.

Run retained TXT/Markdown canonicalization against the same disposable services with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-canonicalization.ps1
```

Run PDF, DOCX, PPTX, and HTML canonicalization through the local text-only Docling backends with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-docling-formats.ps1
```

This check uses generated fixtures and never enables remote fetching, OCR, VLM, or vision calls.

Run bounded canonicalization job retry and lease recovery against disposable services with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-ingestion-jobs.ps1
```

Job records contain stable status and error codes only; raw exception details are not persisted.

Run the deterministic fixed-token fallback projection with exact canonical-node span reconstruction:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-fixed-token-projection.ps1
```

Run parent-child hierarchy persistence and tenant-scoped span preview with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-parent-child-preview.ps1
```

Run the rebuildable OpenSearch BM25 projection and tenant-filtered document search with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-bm25.ps1
```

Run cached deterministic embeddings, OpenSearch k-NN, RRF fusion, and bounded reranking with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-vector-hybrid.ps1
```

This integration check uses a local deterministic fake provider and never reads model credentials.

Run the complete lexical query-to-canonical-evidence-to-source-file chain with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-evidence-citations.ps1
```
