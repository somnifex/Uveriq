from __future__ import annotations

from uuid import UUID, uuid4

from pi_rag.evidence_postgres import PostgresEvidenceRepository

TENANT_ID = UUID("10000000-0000-0000-0000-000000001501")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000001501")


class FakeCursor:
    def __init__(self, owner: "FakeConnection") -> None:
        self._owner = owner

    def execute(self, sql: str, params=None):
        self._owner.executes.append(sql)
        return self._owner._next_result(sql, params)

    def executemany(self, sql: str, params_batch):
        self._owner.executemany_calls.append(sql)
        return None

    def fetchone(self):
        return self._owner.fetchone_results.pop(0)

    def fetchall(self):
        return self._owner.fetchall_results.pop(0)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeConnection:
    def __init__(self) -> None:
        self.executes: list[str] = []
        self.executemany_calls: list[str] = []
        self.fetchone_results: list[tuple] = []
        self.fetchall_results: list[tuple] = []
        self.context_query_count = 0
        self.spans_query_count = 0
        self._prepared = False

    def execute(self, sql: str, params=None):
        self.executes.append(sql)
        return self._next_result(sql, params)

    def cursor(self):
        return FakeCursor(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def _next_result(self, sql: str, params):
        if "from chunks ch" in sql and "document_publications" in sql:
            self.context_query_count += 1
        if "from chunk_spans cs" in sql:
            self.spans_query_count += 1
        return FakeCursor(self)


def _prepare(chunks: int) -> tuple[FakeConnection, tuple[UUID, ...], dict[UUID, tuple]]:
    connection = FakeConnection()
    chunk_ids = tuple(uuid4() for _ in range(chunks))
    contexts: dict[UUID, tuple] = {}
    spans_by_chunk: dict[UUID, list[tuple]] = {}
    context_rows: list[tuple] = []
    span_rows: list[tuple] = []
    for chunk_id in chunk_ids:
        node_id = uuid4()
        quote = "canonical evidence"
        content = quote
        canonical_id = uuid4()
        document_id = uuid4()
        version_id = uuid4()
        source_id = uuid4()
        context = (
            content,
            canonical_id,
            document_id,
            version_id,
            source_id,
            "policy.md",
            "text/markdown",
            25,
        )
        contexts[chunk_id] = context
        spans_by_chunk[chunk_id] = [
            (node_id, 0, len(quote), content, {"line_start": 1, "line_end": 1}),
        ]
        context_rows.append((chunk_id,) + context)
        span_rows.append(
            (chunk_id, node_id, 0, len(quote), content, {"line_start": 1, "line_end": 1})
        )
    # One batched context query result, one batched spans query result.
    connection.fetchall_results.append(context_rows)
    connection.fetchall_results.append(span_rows)
    # Per-chunk evidence upsert (fetchone) and stored-span verification (fetchall).
    for chunk_id in chunk_ids:
        node_id = spans_by_chunk[chunk_id][0][0]
        quote = contexts[chunk_id][0]
        evidence_id = uuid4()
        connection.fetchone_results.append((evidence_id, quote, _sha(quote)))
        connection.fetchall_results.append(
            [(node_id, 0, len(quote), {"line_start": 1, "line_end": 1})]
        )
    return connection, chunk_ids, contexts


def _sha(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_evidence_materialization_batches_context_and_span_queries() -> None:
    connection, chunk_ids, _ = _prepare(chunks=4)
    repository = PostgresEvidenceRepository("postgres://example")
    # psycopg.connect is replaced by patching the module attribute below.
    import pi_rag.evidence_postgres as module

    original = module.psycopg.connect
    module.psycopg.connect = lambda _url: connection
    try:
        results = repository.materialize(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            chunk_ids=chunk_ids,
        )
    finally:
        module.psycopg.connect = original

    assert len(results) == len(chunk_ids)
    assert connection.context_query_count == 1
    assert connection.spans_query_count == 1
    assert connection.executemany_calls, "evidence spans were batch-inserted"


def test_evidence_materialization_preserves_input_order_and_deduplicates() -> None:
    connection, chunk_ids, _ = _prepare(chunks=2)
    repository = PostgresEvidenceRepository("postgres://example")
    import pi_rag.evidence_postgres as module

    original = module.psycopg.connect
    module.psycopg.connect = lambda _url: connection
    try:
        duplicated = chunk_ids + chunk_ids
        results = repository.materialize(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            chunk_ids=duplicated,
        )
    finally:
        module.psycopg.connect = original

    assert tuple(item.chunk_id for item in results) == chunk_ids
