# AGENTS.md

## 1. Scope

This file governs all coding agents working in this repository.

Read this file before making changes.

Use layered context. For a normal task, load only:

```text
AGENTS.md
+ active docs/work-items/TASK-*.md
+ one relevant docs/archive/prompts/*.md
+ architecture/ADR documents required by that task
```

Do not load the complete `docs/` tree by default.

When instructions conflict, use this priority:

```text
Explicit user instruction
> AGENTS.md
> repository architecture/ADR
> implementation plan
> local code convention
```

Do not invent requirements when the repository already provides an answer.

---

## 2. Project

This repository implements a:

```text
Uveriq — Agentic Knowledge Retrieval Platform
```

Core responsibilities:

```text
Document ingestion
Canonical document parsing
Adaptive chunking
BM25 retrieval
Vector retrieval
Graph retrieval
Pi agentic retrieval
Knowledge VFS slow retrieval
Evidence extraction
Citation generation
Source file access
```

Pi is the primary agent runtime.

Do not introduce another primary agent framework unless explicitly requested.

---

## 3. Environment Isolation

All development must remain isolated to this repository and the existing WSL Docker environment.

Do not pollute the host/global environment.

### Python

Python environment:

```text
<repo>/.venv
```

Package/environment manager:

```text
uv
```

Preferred commands:

```bash
uv sync
uv run pytest
uv run python ...
```

Never use:

```bash
sudo pip
pip install --user
global pip install
conda environments
system Python modification
```

Python dependencies belong in:

```text
pyproject.toml
uv.lock
```

### Node

Use repository-local dependencies.

Never install project dependencies globally.

Commit and respect the package-manager lockfile.

### Docker

Development infrastructure uses the Docker installation already available in WSL.

Use:

```text
infra/docker-compose.dev.yml
```

Do not install PostgreSQL, OpenSearch, object storage, or graph databases directly on the host.

Do not modify global Docker configuration.

Do not stop, remove, prune, or modify containers, networks, images, or volumes belonging to other projects.

Project runtime data belongs under:

```text
.runtime/
```

Prefer bind-mounted data directories such as:

```text
.runtime/postgres
.runtime/opensearch
.runtime/object-storage
```

`.runtime/` must remain ignored by Git.

---

## 4. Working Directory

All commands, tests, generated fixtures, intermediate files, migrations, local databases, logs, and temporary runtime state must originate from or remain under this repository.

Do not use unrelated directories for scratch work.

Do not place project artifacts in:

```text
$HOME
/tmp
system site-packages
global application directories
other repositories
```

If temporary files are required, use:

```text
.runtime/tmp/
```

or a test-runner-managed directory inside the repository.

---

## 5. Secrets

Never hardcode secrets.

Never commit:

```text
.env
API keys
Authorization headers
tokens
passwords
private endpoints containing credentials
```

Runtime model credentials are read from the root `.env`.

`.env.example` contains variable names and non-secret examples only.

Expected model variables include:

```text
EMBEDDING_BASE_URL
EMBEDDING_API_KEY
EMBEDDING_MODEL

RERANK_BASE_URL
RERANK_API_KEY
RERANK_MODEL

LLM_BASE_URL
LLM_API_KEY
LLM_MODEL

VISION_BASE_URL
VISION_API_KEY
VISION_MODEL
```

Never print complete credentials.

Logs must redact secrets.

Tests must not snapshot secrets.

---

## 6. Architecture Rules

The system follows:

```text
Raw Source
→ Canonical Knowledge
→ Derived Indexes
```

Canonical data is the source of truth.

The following are rebuildable indexes, not authoritative knowledge stores:

```text
OpenSearch
Vector indexes
Graph indexes
Community summaries
LLM-generated summaries
```

All final citations must resolve to canonical evidence and an original source file.

---

## 7. Core Domain Separation

Do not collapse these concepts:

```text
Document
DocumentVersion
CanonicalDocument
DocumentNode
ChunkProjection
Chunk
Evidence
Citation
SourceFile
Entity
Relationship
```

Specifically:

```text
Document != Chunk
Chunk != Evidence
Evidence != Citation
Graph edge != verified fact
```

---

## 8. Ingestion

Ingestion must be:

```text
versioned
idempotent
retryable
observable
rebuildable
```

Raw files must be retained.

Parsing and chunking are separate stages.

Do not require re-parsing a file simply because a chunking strategy changes.

Derived artifacts must record relevant processor/model versions.

---

## 9. Chunking

Chunking is configurable and profile-driven.

Never assume one global fixed chunk size is sufficient.

Chunking implementations must operate against the canonical document representation.

Support the architecture for:

```text
fixed-token
structure-aware
parent-child
table-aware
semantic
FAQ-aware
clause-aware
code-aware
```

Do not implement all strategies unless required by the active phase.

Prefer simple correct implementations before sophisticated heuristics.

---

## 10. Retrieval

Retrieval uses:

```text
Finder
→ Location
→ Reader
→ Evidence
```

Fast retrieval may use:

```text
BM25
Vector
Hybrid
Metadata
Graph
```

Slow retrieval uses controlled Knowledge VFS tools:

```text
kb_list
kb_find
kb_grep
kb_read
kb_inspect
```

Do not expose unrestricted shell or host filesystem access to the retrieval agent.

---

## 11. Pi Agent

Pi is responsible for:

```text
query interpretation
retrieval planning
tool selection
iterative retrieval
evidence gap detection
controlled slow search
```

Pi is not responsible for:

```text
database storage
score normalization
ACL enforcement
deterministic deduplication
secret management
unbounded filesystem access
```

Agent loops must have explicit budgets.

Do not rely only on LLM self-reported stopping decisions.

---

## 12. Evidence and Citations

Every citation must originate from real canonical evidence.

Do not cite an LLM-generated summary as if it were source material.

Evidence should preserve, when available:

```text
document id
document version
source file id
page
section
node
character/token offsets
bbox
```

Graph search results must resolve back to supporting Evidence before appearing as factual citations.

---

## 13. Search API

Public search behavior must remain independent of the underlying search engine.

Do not expose raw OpenSearch or database response schemas to frontend consumers.

Stable output model:

```text
query
results
citations
source_files
meta
```

Search results should normally be document-level.

Citations are evidence-level.

---

## 14. Providers

External model services must be behind interfaces:

```text
EmbeddingProvider
RerankProvider
LLMProvider
VisionProvider
```

Business logic must not hardcode provider-specific request code throughout the codebase.

Keep HTTP integration concentrated in provider adapters.

---

## 15. Test Boundaries

Tests are classified as:

```text
unit
integration
live-model
e2e
```

### Unit

Must not:

```text
call real model APIs
require Docker
access external network
```

Use deterministic mocks/fakes.

### Integration

May use project-local Docker services.

Must never connect to unrelated host databases or services.

### Live Model

May use `.env` credentials.

Must be explicitly selected.

Must not run as part of the default unit test command.

### E2E

Must use only project-managed services and fixtures.

---

## 16. Before Declaring Completion

Run relevant tests.

Do not say a feature is complete merely because the code compiles.

Verify the actual behavioral path.

For search-related work, verify where relevant:

```text
query
→ retrieval
→ evidence
→ citation
→ source file
```

For ingestion-related work:

```text
upload
→ parse
→ canonical document
→ chunk/index
→ searchable
```

---

## 17. Coding Style

Write concise production code.

Avoid common LLM coding patterns.

Do not add explanatory comments for obvious operations.

Bad:

```python
# Initialize the result list
results = []
```

Bad:

```python
# Loop through all documents and add each document to the output
for document in documents:
    ...
```

Comments should explain only:

```text
non-obvious reasoning
protocol constraints
algorithmic caveats
security constraints
important invariants
```

Prefer:

```text
clear name
small function
strong type
test
```

over long comments.

---

## 18. Docstrings

Do not write essay-style docstrings.

Docstrings are appropriate for:

```text
public APIs
non-obvious behavior
complex algorithms
external contracts
```

Private helpers generally do not need docstrings when the code is self-explanatory.

---

## 19. Abstraction Discipline

Do not over-engineer.

Avoid:

```text
interfaces with one speculative implementation and no clear boundary
deep inheritance hierarchies
generic factories without need
unnecessary service layers
one class per trivial operation
```

Create an abstraction when it protects a real replaceable boundary such as:

```text
ObjectStore
SearchBackend
GraphStore
EmbeddingProvider
RerankProvider
LLMProvider
Chunker
Finder
Reader
```

---

## 20. Dependency Discipline

Before adding a dependency:

1. Check whether the repository already solves the problem.
2. Prefer standard library where reasonable.
3. Prefer maintained, commercially usable OSS.
4. Avoid adding a second framework for an already-owned concern.
5. Record non-obvious architecture dependencies in an ADR.

Do not casually add:

```text
LangChain
LangGraph
LlamaIndex
Haystack
```

to core orchestration.

---

## 21. Database Changes

Schema changes require migrations.

Do not manually mutate development databases as the only implementation.

Migrations must be reproducible from an empty project-local database.

Tests should prove critical migration behavior where reasonable.

---

## 22. Idempotency

Ingestion and indexing operations must be safe to retry.

Use stable content/version keys.

Do not create duplicate chunks, embeddings, graph assertions, or jobs because a worker retried.

---

## 23. File Safety

Never remove or overwrite user source files without an explicit operation.

Generated artifacts belong in controlled runtime directories.

Do not recursively delete directories unless their ownership by this repository is certain.

Never execute broad commands such as:

```bash
docker system prune
docker volume prune
rm -rf ~
rm -rf /tmp/*
```

---

## 24. External Commands

Prefer precise commands.

Do not use `sudo` for project development.

Do not modify shell profiles.

Do not install OS packages unless explicitly necessary and approved.

If a required dependency is unavailable, report it rather than changing the host environment aggressively.

---

## 25. Error Handling

Do not swallow errors.

Errors should preserve useful context without leaking secrets.

Use typed/domain errors where they improve handling.

Differentiate:

```text
user input error
provider error
temporary infrastructure error
permanent ingestion error
authorization error
internal bug
```

---

## 26. Logging

Use structured logs.

Useful identifiers include:

```text
request_id
agent_run_id
tenant_id
knowledge_base_id
document_id
document_version_id
job_id
```

Do not log:

```text
API keys
Authorization headers
full private document contents by default
hidden model reasoning
```

---

## 27. Agent Observability

Expose execution traces such as:

```text
hybrid search
graph search
kb_grep
kb_read
rerank
citation validation
```

Do not expose chain-of-thought.

Trace:

```text
tool name
duration
result count
status
safe input summary
```

---

## 28. Planning

For implementation work, maintain an active work item under:

```text
docs/work-items/TASK-*.md
```

Keep `docs/development/STATUS.md` factual and update `docs/development/ROADMAP.md`
only when milestone scope changes.

Work items should be actionable and concise.

Use:

```text
Goal
Scope
Dependencies
Acceptance Criteria
Tests
Status
```

Do not turn plan files into progress diaries.

---

## 29. ADRs

Use:

```text
docs/adr/
```

for meaningful architecture decisions.

Keep ADRs short:

```text
Context
Decision
Consequences
```

Do not create ADRs for trivial implementation details.

---

## 30. Change Scope

Do not refactor unrelated areas while implementing a task.

If unrelated defects are discovered:

```text
record them
or fix them only when required for current correctness
```

Avoid opportunistic large rewrites.

---

## 31. Agent Communication

Keep status updates concise.

Do not produce long tutorials about changes just made.

Final task reports should normally contain only:

```text
Implemented
Tests
Remaining issues
```

Mention exact commands used when useful.

---

## 32. Definition of Safe Development

At any time it should be possible to determine that:

```text
Python packages live in .venv
Node packages are repository-local
databases run in project Docker compose
persistent dev state belongs to .runtime
secrets belong to .env
tests run from this repository
no unrelated machine state was modified
```

If an action violates one of these invariants, do not perform it without explicit user approval.

---

## 33. First Action for Any Coding Agent

Before writing code:

```text
1. Read AGENTS.md.
2. Inspect repository structure.
3. Read the active work item.
4. Read only relevant architecture documents and ADRs.
5. Check existing tests.
6. Determine the smallest current milestone.
7. Implement and verify that milestone.
```

Do not begin by generating a large replacement codebase without inspecting what already exists.
