import assert from "node:assert/strict";
import test from "node:test";

import { buildControlPlane } from "../src/app.js";
import {
  StaticBearerAuthenticator,
  type ApiAuthenticator,
  type ApiPrincipal,
} from "../src/auth.js";
import { checkPlatformHealth, type HealthProbe } from "../src/health.js";
import { InMemoryAuditSink } from "../src/audit.js";
import { DefaultLogger } from "../src/logging.js";
import { TokenBucketRateLimiter } from "../src/rate-limit.js";
import {
  KnowledgeBaseConflictError,
  KnowledgeBaseService,
  type KnowledgeBaseRepository,
} from "../src/knowledge-bases.js";
import type { DocumentService } from "../src/documents.js";
import type { DocumentItem, IngestionJobItem } from "@pi-rag/contracts";
import type { RetrievalService } from "../src/search.js";

test("control plane can be constructed without external services", async () => {
  const app = buildControlPlane();
  const response = await app.inject({ method: "GET", url: "/not-implemented" });

  assert.equal(response.statusCode, 404);
  await app.close();
});

test("health endpoint reports configuration is unavailable when no config is supplied", async () => {
  const app = buildControlPlane();
  const response = await app.inject({ method: "GET", url: "/health" });

  assert.equal(response.statusCode, 503);
  assert.deepEqual(response.json().dependencies.configuration, {
    status: "unavailable",
    code: "invalid_configuration",
  });
  await app.close();
});

test("health endpoint reports every ready dependency", async () => {
  const probes: HealthProbe[] = [
    { name: "postgresql", check: async () => undefined },
    { name: "opensearch", check: async () => undefined },
    { name: "object_storage", check: async () => undefined },
  ];
  const app = buildControlPlane({ healthCheck: () => checkPlatformHealth(probes) });

  const response = await app.inject({ method: "GET", url: "/health" });

  assert.equal(response.statusCode, 200);
  assert.equal(response.json().status, "ready");
  await app.close();
});

test("health endpoint identifies a failed dependency without exposing its error", async () => {
  const sentinel = "credential-must-not-leak";
  const probes: HealthProbe[] = [
    { name: "postgresql", check: async () => undefined },
    {
      name: "opensearch",
      check: async () => {
        throw new Error(sentinel);
      },
    },
    { name: "object_storage", check: async () => undefined },
  ];
  const app = buildControlPlane({ healthCheck: () => checkPlatformHealth(probes) });

  const response = await app.inject({ method: "GET", url: "/health" });
  const body = response.body;

  assert.equal(response.statusCode, 503);
  assert.deepEqual(response.json().dependencies.opensearch, {
    status: "unavailable",
    code: "connection_failed",
  });
  assert.doesNotMatch(body, new RegExp(sentinel));
  await app.close();
});

test("health endpoint bounds a stalled dependency", async () => {
  const probes: HealthProbe[] = [
    { name: "postgresql", check: () => new Promise(() => undefined) },
    { name: "opensearch", check: async () => undefined },
    { name: "object_storage", check: async () => undefined },
  ];
  const app = buildControlPlane({
    healthCheck: () => checkPlatformHealth(probes, { timeoutMs: 10 }),
  });

  const response = await app.inject({ method: "GET", url: "/health" });

  assert.equal(response.statusCode, 503);
  assert.equal(response.json().dependencies.postgresql.code, "timeout");
  await app.close();
});

function knowledgeBaseFixture() {
  const item = {
    id: "20000000-0000-4000-8000-000000000001",
    slug: "policies",
    name: "Policies",
    created_at: "2026-08-15T00:00:00.000Z",
  };
  const tenants: string[] = [];
  const repository: KnowledgeBaseRepository = {
    list: async (tenantId) => {
      tenants.push(tenantId);
      return [item];
    },
    create: async (tenantId, input) => {
      tenants.push(tenantId);
      if (input.name === "Conflict") throw new KnowledgeBaseConflictError("Slug conflict.");
      return { item: { ...item, slug: input.slug, name: input.name }, created: true };
    },
  };
  return { item, tenants, service: new KnowledgeBaseService(repository) };
}

test("protected knowledge routes reject missing and invalid workspace keys", async () => {
  const sentinel = "synthetic-secret-workspace-key";
  const fixture = knowledgeBaseFixture();
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator(
      sentinel,
      "10000000-0000-4000-8000-000000000001",
    ),
    knowledgeBases: fixture.service,
  });

  const missing = await app.inject({ method: "GET", url: "/v1/knowledge-bases" });
  const invalid = await app.inject({
    method: "GET",
    url: "/v1/knowledge-bases",
    headers: { authorization: "Bearer wrong" },
  });

  assert.equal(missing.statusCode, 401);
  assert.equal(invalid.statusCode, 401);
  assert.equal(invalid.headers["www-authenticate"], "Bearer");
  assert.doesNotMatch(missing.body + invalid.body, new RegExp(sentinel));
  assert.deepEqual(fixture.tenants, []);
  await app.close();
});

test("authenticated list and create use only the principal tenant", async () => {
  const tenantId = "10000000-0000-4000-8000-000000000001";
  const fixture = knowledgeBaseFixture();
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator("workspace-key", tenantId),
    knowledgeBases: fixture.service,
  });
  const headers = { authorization: "Bearer workspace-key" };

  const listed = await app.inject({ method: "GET", url: "/v1/knowledge-bases", headers });
  const created = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases",
    headers,
    payload: { slug: "handbook", name: "Employee Handbook", tenantId: "attacker" },
  });

  assert.equal(listed.statusCode, 200);
  assert.deepEqual(listed.json().items, [fixture.item]);
  assert.equal(created.statusCode, 400);
  assert.deepEqual(created.json(), {
    error: { code: "invalid_request", message: "Request body is invalid." },
  });
  assert.deepEqual(fixture.tenants, [tenantId]);

  const accepted = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases",
    headers,
    payload: { slug: "handbook", name: "Employee Handbook" },
  });
  assert.equal(accepted.statusCode, 201);
  assert.deepEqual(fixture.tenants, [tenantId, tenantId]);
  await app.close();
});

test("knowledge base conflicts use a stable error envelope", async () => {
  const fixture = knowledgeBaseFixture();
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator(
      "workspace-key",
      "10000000-0000-4000-8000-000000000001",
    ),
    knowledgeBases: fixture.service,
  });
  const response = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases",
    headers: { authorization: "Bearer workspace-key" },
    payload: { slug: "policies", name: "Conflict" },
  });

  assert.equal(response.statusCode, 409);
  assert.equal(response.json().error.code, "slug_conflict");
  await app.close();
});

function documentFixture(): {
  service: DocumentService;
  tenants: string[];
  item: DocumentItem;
} {
  const item: DocumentItem = {
    document_id: "30000000-0000-4000-8000-000000000001",
    document_version_id: "40000000-0000-4000-8000-000000000001",
    source_file_id: "50000000-0000-4000-8000-000000000001",
    external_key: "policy",
    title: "Policy",
    version_number: 1,
    filename: "policy.md",
    media_type: "text/markdown",
    byte_size: 25,
    status: "ready",
    job_id: "60000000-0000-4000-8000-000000000001",
    job_status: "succeeded",
    projection_id: "90000000-0000-4000-8000-000000000001",
    created_at: "2026-08-15T00:00:00Z",
  };
  const tenants: string[] = [];
  const job: IngestionJobItem = {
    id: item.job_id!,
    source_file_id: item.source_file_id,
    stage: "deliver",
    processor_name: "pi-document-delivery",
    processor_version: "1",
    status: "succeeded",
    attempt_count: 1,
    max_attempts: 3,
    next_attempt_at: null,
    lease_expires_at: null,
    started_at: item.created_at,
    finished_at: item.created_at,
    last_error_code: null,
    output_canonical_document_id: "70000000-0000-4000-8000-000000000001",
    created_at: item.created_at,
    updated_at: item.created_at,
  };
  return {
    item,
    tenants,
    service: {
      upload: async (tenantId, _knowledgeBaseId, input) => {
        tenants.push(tenantId);
        assert.equal(input.content.toString(), "# Policy\n\nRetain evidence.");
        return item;
      },
      list: async (tenantId) => {
        tenants.push(tenantId);
        return { items: [item] };
      },
      getJob: async (tenantId) => {
        tenants.push(tenantId);
        return job;
      },
      getSource: async (tenantId) => {
        tenants.push(tenantId);
        return {
          content: Buffer.from("source-bytes"),
          mediaType: "text/markdown",
          disposition: "attachment; filename=policy.md",
        };
      },
    },
  };
}

function uploadPayload(boundary: string): Buffer {
  return Buffer.from(
    [
      `--${boundary}\r\nContent-Disposition: form-data; name="title"\r\n\r\nPolicy\r\n`,
      `--${boundary}\r\nContent-Disposition: form-data; name="external_key"\r\n\r\npolicy\r\n`,
      `--${boundary}\r\nContent-Disposition: form-data; name="file"; filename="policy.md"\r\nContent-Type: text/markdown\r\n\r\n# Policy\n\nRetain evidence.\r\n`,
      `--${boundary}--\r\n`,
    ].join(""),
  );
}

test("document routes preserve authenticated tenant scope across upload and source access", async () => {
  const tenantId = "10000000-0000-4000-8000-000000000001";
  const fixture = documentFixture();
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator("workspace-key", tenantId),
    documents: fixture.service,
  });
  const headers = { authorization: "Bearer workspace-key" };
  const boundary = "pi-rag-test-boundary";

  const upload = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases/20000000-0000-4000-8000-000000000001/documents",
    headers: { ...headers, "content-type": `multipart/form-data; boundary=${boundary}` },
    payload: uploadPayload(boundary),
  });
  const listed = await app.inject({
    method: "GET",
    url: "/v1/knowledge-bases/20000000-0000-4000-8000-000000000001/documents",
    headers,
  });
  const source = await app.inject({
    method: "GET",
    url: `/v1/source-files/${fixture.item.source_file_id}`,
    headers,
  });

  assert.equal(upload.statusCode, 201);
  assert.equal(upload.json().status, "ready");
  assert.equal(listed.json().items[0].projection_id, fixture.item.projection_id);
  assert.equal(source.body, "source-bytes");
  assert.equal(source.headers["content-type"], "text/markdown");
  assert.deepEqual(fixture.tenants, [tenantId, tenantId, tenantId]);
  await app.close();
});

test("document upload authenticates before consuming the multipart body", async () => {
  const fixture = documentFixture();
  const app = buildControlPlane({ documents: fixture.service });
  const response = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases/20000000-0000-4000-8000-000000000001/documents",
    headers: { "content-type": "multipart/form-data; boundary=missing" },
    payload: Buffer.from("private-content"),
  });

  assert.equal(response.statusCode, 503);
  assert.deepEqual(fixture.tenants, []);
  assert.doesNotMatch(response.body, /private-content/);
  await app.close();
});

function retrievalFixture(): RetrievalService {
  return {
    search: async (_tenantId, _knowledgeBaseId, query) => ({
      query,
      results: [
        {
          document_id: "document-1",
          document_version_id: "version-1",
          title: "Policy",
          score: 1,
          citation_ids: ["citation-evidence-1"],
          snippet: "canonical evidence",
        },
      ],
      citations: [
        {
          id: "citation-evidence-1",
          evidence_ids: ["evidence-1"],
          source_file_id: "source-1",
          quote: "canonical evidence",
          page: null,
          section: null,
          locator: {
            quality: "unavailable",
            page: null,
            bbox: null,
            line_start: null,
            line_end: null,
            section: null,
          },
        },
      ],
      source_files: [
        {
          id: "source-1",
          document_version_id: "version-1",
          filename: "policy.md",
          media_type: "text/markdown",
          byte_size: 20,
          access_path: "/v1/source-files/source-1",
        },
      ],
      meta: {
        request_id: "request-1",
        route: "fast",
        duration_ms: 1,
        warnings: [],
        trace: [],
      },
    }),
    preview: async (_tenantId, projectionId) => ({ projection_id: projectionId, chunks: [] }),
    candidates: async () => [],
    evidence: async () => [],
    assemble: async (_tenantId, _knowledgeBaseId, query, candidates) => ({
      query,
      results: candidates.map((candidate) => ({
        document_id: candidate.document_id,
        document_version_id: candidate.document_version_id,
        title: candidate.title,
        score: candidate.score,
        citation_ids: candidate.chunk_ids.map((id) => `citation-${id}`),
        snippet: candidate.snippet,
      })),
      citations: candidates.flatMap((candidate) =>
        candidate.chunk_ids.map((id) => ({
          id: `citation-${id}`,
          evidence_ids: [id],
          source_file_id: "source-1",
          quote: candidate.snippet,
          page: null,
          section: null,
          locator: {
            quality: "unavailable",
            page: null,
            bbox: null,
            line_start: null,
            line_end: null,
            section: null,
          },
        })),
      ),
      source_files: [
        {
          id: "source-1",
          document_version_id: candidates[0]?.document_version_id ?? "",
          filename: "policy.md",
          media_type: "text/markdown",
          byte_size: 20,
          access_path: "/v1/source-files/source-1",
        },
      ],
      meta: {
        request_id: "assembled-1",
        route: "fast",
        duration_ms: 1,
        warnings: [],
        trace: [
          {
            tool: "evidence_read",
            status: "succeeded",
            duration_ms: 1,
            result_count: candidates.length,
            input_summary: "evidence",
          },
        ],
      },
    }),
    capabilities: async () => ({
      retrieval: { bm25: true },
      unavailable_reasons: { retrieval: {} },
    }),
    graphSearch: async () => [],
  };
}

test("search keeps results, citations, and sources distinct and degrades unavailable agent routes", async () => {
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator(
      "workspace-key",
      "10000000-0000-4000-8000-000000000001",
    ),
    retrieval: retrievalFixture(),
  });
  const response = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases/kb-1/search",
    headers: { authorization: "Bearer workspace-key" },
    payload: { query: "retention", route: "auto" },
  });

  assert.equal(response.statusCode, 200);
  assert.equal(response.json().meta.route, "fast");
  assert.deepEqual(response.json().meta.warnings, ["agent_route_unavailable"]);
  assert.equal(response.json().results[0].citation_ids[0], "citation-evidence-1");
  assert.equal(response.json().citations[0].source_file_id, "source-1");
  await app.close();
});

test("agent search assembles the response from Pi's evidence selection", async () => {
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator(
      "workspace-key",
      "10000000-0000-4000-8000-000000000001",
    ),
    retrieval: retrievalFixture(),
    agentSearch: {
      run: async () => ({
        route: "deep",
        finalText: "must not enter the search contract",
        turns: 2,
        toolCalls: 1,
        stopReason: "completed",
        trace: [{ tool: "hybrid_search", status: "succeeded", durationMs: 3, resultCount: 1 }],
        selection: [
          {
            document_id: "document-1",
            document_version_id: "version-1",
            title: "Policy",
            score: 1,
            chunk_ids: ["chunk-1"],
            snippet: "canonical evidence",
          },
        ],
      }),
    },
  });
  const response = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases/kb-1/search",
    headers: { authorization: "Bearer workspace-key" },
    payload: { query: "retention", route: "deep" },
  });

  assert.equal(response.statusCode, 200);
  assert.equal(response.json().meta.route, "deep");
  assert.deepEqual(response.json().meta.trace[0], {
    tool: "hybrid_search",
    status: "succeeded",
    duration_ms: 3,
    result_count: 1,
    input_summary: "bounded Pi retrieval tool",
  });
  assert.equal(response.json().results[0].citation_ids[0], "citation-chunk-1");
  assert.equal("finalText" in response.json(), false);
  await app.close();
});

test("agent search with no selection degrades to the FAST response", async () => {
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator(
      "workspace-key",
      "10000000-0000-4000-8000-000000000001",
    ),
    retrieval: retrievalFixture(),
    agentSearch: {
      run: async () => ({
        route: "auto",
        finalText: "no useful selection",
        turns: 1,
        toolCalls: 0,
        stopReason: "completed",
        trace: [],
        selection: [],
      }),
    },
  });
  const response = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases/kb-1/search",
    headers: { authorization: "Bearer workspace-key" },
    payload: { query: "retention", route: "auto" },
  });

  assert.equal(response.json().meta.route, "fast");
  assert.deepEqual(response.json().meta.warnings, ["pi_selection_unavailable"]);
  assert.equal(response.json().results[0].citation_ids[0], "citation-evidence-1");
  await app.close();
});

test("capability settings expose model identities without credential fields", async () => {
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator(
      "workspace-key",
      "10000000-0000-4000-8000-000000000001",
    ),
    capabilities: {
      retrieval: { bm25: true, vector: false, rerank: false, graph: false, knowledge_vfs: false },
      agent_routes: ["fast"],
      models: { embedding: "embed-model", rerank: "rerank-model", llm: "llm-model", vision: null },
      scope: { knowledge_base_id: null },
      unavailable_reasons: {
        retrieval: {
          vector: "adapter_unavailable",
          rerank: "adapter_unavailable",
          graph: "tool_unavailable",
          knowledge_vfs: "tool_unavailable",
        },
        agent_routes: { auto: "disabled", deep: "disabled" },
      },
    },
  });
  const response = await app.inject({
    method: "GET",
    url: "/v1/settings/capabilities",
    headers: { authorization: "Bearer workspace-key" },
  });

  assert.equal(response.statusCode, 200);
  assert.equal(response.json().models.llm, "llm-model");
  assert.doesNotMatch(response.body, /api[_-]?key|token|secret/i);
  await app.close();
});

test("capability settings expose only published FAST retrieval for the authenticated scope", async () => {
  const scopes: Array<[string, string]> = [];
  const retrieval: RetrievalService = {
    ...retrievalFixture(),
    capabilities: async (tenantId, knowledgeBaseId) => {
      scopes.push([tenantId, knowledgeBaseId]);
      return { retrieval: { bm25: true }, unavailable_reasons: { retrieval: {} } };
    },
  };
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator("workspace-key", "tenant-1"),
    retrieval,
  });
  const response = await app.inject({
    method: "GET",
    url: "/v1/settings/capabilities?knowledge_base_id=kb-ready",
    headers: { authorization: "Bearer workspace-key" },
  });
  const body = response.json();

  assert.equal(response.statusCode, 200);
  assert.deepEqual(scopes, [["tenant-1", "kb-ready"]]);
  assert.deepEqual(body.scope, { knowledge_base_id: "kb-ready" });
  assert.deepEqual(body.retrieval, {
    bm25: true,
    vector: false,
    rerank: false,
    graph: false,
    knowledge_vfs: false,
  });
  assert.deepEqual(body.agent_routes, ["fast"]);
  assert.deepEqual(body.models, {
    embedding: null,
    rerank: null,
    llm: null,
    vision: null,
  });
  assert.deepEqual(body.unavailable_reasons.retrieval, {
    vector: "adapter_unavailable",
    rerank: "adapter_unavailable",
    graph: "tool_unavailable",
    knowledge_vfs: "tool_unavailable",
  });
  assert.deepEqual(body.unavailable_reasons.agent_routes, {
    auto: "adapter_unavailable",
    deep: "adapter_unavailable",
  });
  await app.close();
});

test("capability settings preserve safe scoped readiness reasons", async () => {
  const retrieval: RetrievalService = {
    ...retrievalFixture(),
    capabilities: async () => ({
      retrieval: { bm25: false },
      unavailable_reasons: { retrieval: { bm25: "provider_unhealthy" } },
    }),
  };
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator("workspace-key", "tenant-1"),
    retrieval,
  });
  const response = await app.inject({
    method: "GET",
    url: "/v1/settings/capabilities?knowledge_base_id=kb-unavailable",
    headers: { authorization: "Bearer workspace-key" },
  });

  assert.equal(response.statusCode, 200);
  assert.equal(response.json().retrieval.bm25, false);
  assert.deepEqual(response.json().agent_routes, []);
  assert.equal(
    response.json().unavailable_reasons.retrieval.bm25,
    "provider_unhealthy",
  );
  assert.equal(
    response.json().unavailable_reasons.agent_routes.fast,
    "provider_unhealthy",
  );
  await app.close();
});

test("capability settings fail closed without leaking retrieval errors", async () => {
  const retrieval: RetrievalService = {
    ...retrievalFixture(),
    capabilities: async () => {
      throw new Error("private-provider-detail");
    },
  };
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator("workspace-key", "tenant-1"),
    retrieval,
  });
  const response = await app.inject({
    method: "GET",
    url: "/v1/settings/capabilities?knowledge_base_id=kb-error",
    headers: { authorization: "Bearer workspace-key" },
  });

  assert.equal(response.statusCode, 200);
  assert.equal(response.json().retrieval.bm25, false);
  assert.equal(
    response.json().unavailable_reasons.retrieval.bm25,
    "service_unavailable",
  );
  assert.doesNotMatch(response.body, /private-provider-detail/);
  await app.close();
});

test("capability settings do not probe retrieval without a knowledge-base scope", async () => {
  let calls = 0;
  const retrieval: RetrievalService = {
    ...retrievalFixture(),
    capabilities: async () => {
      calls += 1;
      return { retrieval: { bm25: true }, unavailable_reasons: { retrieval: {} } };
    },
  };
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator("workspace-key", "tenant-1"),
    retrieval,
  });
  const response = await app.inject({
    method: "GET",
    url: "/v1/settings/capabilities",
    headers: { authorization: "Bearer workspace-key" },
  });

  assert.equal(response.statusCode, 200);
  assert.equal(calls, 0);
  assert.deepEqual(response.json().scope, { knowledge_base_id: null });
  assert.equal(response.json().retrieval.bm25, false);
  assert.equal(response.json().unavailable_reasons.retrieval.bm25, "index_not_ready");
  await app.close();
});

test("capability settings report a missing retrieval adapter for a scoped knowledge base", async () => {
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator("workspace-key", "tenant-1"),
  });
  const response = await app.inject({
    method: "GET",
    url: "/v1/settings/capabilities?knowledge_base_id=kb-1",
    headers: { authorization: "Bearer workspace-key" },
  });

  assert.equal(response.statusCode, 200);
  assert.equal(response.json().retrieval.bm25, false);
  assert.equal(
    response.json().unavailable_reasons.retrieval.bm25,
    "adapter_unavailable",
  );
  assert.equal(
    response.json().unavailable_reasons.agent_routes.fast,
    "adapter_unavailable",
  );
  await app.close();
});

class FixedPrincipalAuthenticator implements ApiAuthenticator {
  constructor(private readonly principal: ApiPrincipal) {}

  authenticate(authorization: string | undefined): ApiPrincipal | undefined {
    if (authorization === "Bearer viewer-token") return this.principal;
    return undefined;
  }
}

test("a viewer principal is forbidden from mutating routes but can read", async () => {
  const audit = new InMemoryAuditSink();
  const tenantId = "10000000-0000-4000-8000-000000000001";
  const fixture = knowledgeBaseFixture();
  const app = buildControlPlane({
    authenticator: new FixedPrincipalAuthenticator({
      subject: "viewer-1",
      tenantId,
      roles: ["viewer"],
    }),
    knowledgeBases: fixture.service,
    auditSink: audit,
  });
  const headers = { authorization: "Bearer viewer-token" };

  const created = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases",
    headers,
    payload: { slug: "handbook", name: "Employee Handbook" },
  });
  const listed = await app.inject({ method: "GET", url: "/v1/knowledge-bases", headers });

  assert.equal(created.statusCode, 403);
  assert.equal(created.json().error.code, "forbidden");
  assert.equal(listed.statusCode, 200);
  const denied = audit.events.find(
    (event) => event.action === "auth.denied" && event.outcome === "denied",
  );
  assert.ok(denied, "an authorization denial audit event was recorded");
  assert.equal(denied!.subject, "viewer-1");
  assert.equal(denied!.tenantId, tenantId);
  await app.close();
});

test("rate limiter returns 429 with retry-after when the budget is exhausted", async () => {
  const tenantId = "10000000-0000-4000-8000-000000000001";
  const fixture = knowledgeBaseFixture();
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator("workspace-key", tenantId),
    knowledgeBases: fixture.service,
    rateLimiter: new TokenBucketRateLimiter(
      { capacity: 1, refillPerSecond: 1 },
      () => 0,
    ),
  });
  const headers = { authorization: "Bearer workspace-key" };

  const first = await app.inject({ method: "GET", url: "/v1/knowledge-bases", headers });
  const second = await app.inject({ method: "GET", url: "/v1/knowledge-bases", headers });

  assert.equal(first.statusCode, 200);
  assert.equal(second.statusCode, 429);
  assert.equal(second.json().error.code, "rate_limited");
  assert.ok(second.headers["retry-after"]);
  await app.close();
});

test("request correlation id is propagated to the response and logs", async () => {
  const captured: Record<string, unknown>[] = [];
  const tenantId = "10000000-0000-4000-8000-000000000001";
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator("workspace-key", tenantId),
    retrieval: retrievalFixture(),
    logger: new DefaultLogger(
      { write: (record) => captured.push(record) },
      { service: "control-plane" },
    ),
  });
  const headers = {
    authorization: "Bearer workspace-key",
    "x-request-id": "caller-request-123",
  };
  const response = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases/kb-1/search",
    headers,
    payload: { query: "retention", route: "fast" },
  });

  assert.equal(response.statusCode, 200);
  assert.equal(response.json().meta.request_id, "caller-request-123");
  const started = captured.find(
    (record) => record.event === "search.started",
  );
  assert.ok(started);
  assert.equal(started!.request_id, "caller-request-123");
  const completed = captured.find(
    (record) => record.event === "request.completed",
  );
  assert.ok(completed);
  assert.equal(completed!.request_id, "caller-request-123");
  const secretFree = JSON.stringify(captured);
  assert.doesNotMatch(secretFree, /workspace-key|authorization/i);
  await app.close();
});

test("agent routes generate an agent run id correlated in logs", async () => {
  const captured: Record<string, unknown>[] = [];
  const tenantId = "10000000-0000-4000-8000-000000000001";
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator("workspace-key", tenantId),
    retrieval: retrievalFixture(),
    agentSearch: {
      run: async () => ({
        route: "auto",
        finalText: "ignored",
        turns: 1,
        toolCalls: 0,
        stopReason: "completed",
        trace: [],
        selection: [
          {
            document_id: "document-1",
            document_version_id: "version-1",
            title: "Policy",
            score: 1,
            chunk_ids: ["chunk-1"],
            snippet: "canonical evidence",
          },
        ],
      }),
    },
    logger: new DefaultLogger(
      { write: (record) => captured.push(record) },
      { service: "control-plane" },
    ),
  });
  const response = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases/kb-1/search",
    headers: {
      authorization: "Bearer workspace-key",
      "x-request-id": "agent-run-request",
    },
    payload: { query: "retention", route: "auto" },
  });

  assert.equal(response.statusCode, 200);
  assert.equal(response.json().meta.request_id, "agent-run-request");
  const started = captured.find((record) => record.event === "search.started");
  assert.ok(started!.agent_run_id, "an agent_run_id was attached to the search log");
  const completed = captured.find((record) => record.event === "search.completed");
  assert.ok(completed!.agent_run_id);
  await app.close();
});

test("capabilities report graph, knowledge_vfs, auto, and deep as available when tooling is configured and bm25 is ready", async () => {
  const retrieval: RetrievalService = {
    ...retrievalFixture(),
    capabilities: async () => ({
      retrieval: { bm25: true },
      unavailable_reasons: { retrieval: {} },
    }),
  };
  const app = buildControlPlane({
    authenticator: new StaticBearerAuthenticator("workspace-key", "tenant-1"),
    retrieval,
    config: {
      databaseUrl: { reveal: () => "postgres://x" } as never,
      opensearchUrl: new URL("http://opensearch"),
      objectStorage: {
        endpoint: new URL("http://obj"),
        accessKey: { reveal: () => "k" } as never,
        secretKey: { reveal: () => "s" } as never,
        bucket: "b",
      },
      embedding: { baseUrl: new URL("http://e"), apiKey: { reveal: () => "k" } as never, model: "embed" },
      rerank: { baseUrl: new URL("http://r"), apiKey: { reveal: () => "k" } as never, model: "rerank" },
      llm: { baseUrl: new URL("http://l"), apiKey: { reveal: () => "k" } as never, model: "llm-model" },
      vision: undefined,
      auth: undefined,
      delivery: undefined,
    } as never,
    agentSearch: { run: async () => ({ route: "auto", finalText: "", turns: 0, toolCalls: 0, stopReason: "completed", trace: [], selection: [] }) },
  });
  const response = await app.inject({
    method: "GET",
    url: "/v1/settings/capabilities?knowledge_base_id=kb-ready",
    headers: { authorization: "Bearer workspace-key" },
  });

  assert.equal(response.statusCode, 200);
  const body = response.json();
  assert.equal(body.retrieval.bm25, true);
  assert.equal(body.retrieval.graph, true);
  assert.equal(body.retrieval.knowledge_vfs, true);
  assert.deepEqual(body.agent_routes, ["fast", "auto", "deep"]);
  assert.equal(body.unavailable_reasons.retrieval.graph, undefined);
  assert.equal(body.unavailable_reasons.retrieval.knowledge_vfs, undefined);
  await app.close();
});

