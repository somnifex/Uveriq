import assert from "node:assert/strict";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

import { buildControlPlane } from "./app.js";
import { StaticBearerAuthenticator } from "./auth.js";
import { InternalDocumentService } from "./documents.js";
import { evaluateDataset, type EvaluationDataset } from "./evaluation.js";
import { PostgresKnowledgeBaseRepository } from "./knowledge-bases-postgres.js";
import { KnowledgeBaseService } from "./knowledge-bases.js";
import { InternalRetrievalService } from "./search.js";

const databaseUrl = process.env.DATABASE_URL;
const deliveryUrl = process.env.INTERNAL_DELIVERY_URL;
const internalToken = process.env.INTERNAL_SERVICE_TOKEN;
const opensearchUrl = process.env.OPENSEARCH_URL;
if (!databaseUrl || !deliveryUrl || !internalToken || !opensearchUrl) {
  throw new Error("Document delivery integration configuration is incomplete.");
}

const tenantId = "10000000-0000-4000-8000-000000001801";
const otherTenantId = "10000000-0000-4000-8000-000000001802";
const workspaceKey = "synthetic-delivery-workspace-key";
const repository = new PostgresKnowledgeBaseRepository(databaseUrl);
const documents = new InternalDocumentService(new URL(deliveryUrl), internalToken);
const retrieval = new InternalRetrievalService(new URL(deliveryUrl), internalToken);
const app = buildControlPlane({
  authenticator: new StaticBearerAuthenticator(workspaceKey, tenantId),
  knowledgeBases: new KnowledgeBaseService(repository),
  documents,
  retrieval,
});
const otherApp = buildControlPlane({
  authenticator: new StaticBearerAuthenticator(workspaceKey, otherTenantId),
  documents,
  retrieval,
});
const authorization = { authorization: `Bearer ${workspaceKey}` };

function multipart(boundary: string): Buffer {
  return Buffer.from(
    [
      `--${boundary}\r\nContent-Disposition: form-data; name="title"\r\n\r\nRetention Policy\r\n`,
      `--${boundary}\r\nContent-Disposition: form-data; name="external_key"\r\n\r\nretention-policy\r\n`,
      `--${boundary}\r\nContent-Disposition: form-data; name="file"; filename="retention.md"\r\nContent-Type: text/markdown\r\n\r\n# Retention Policy\n\nCanonical originals must remain available for every citation.\r\n`,
      `--${boundary}--\r\n`,
    ].join(""),
  );
}

try {
  const createdKnowledgeBase = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases",
    headers: authorization,
    payload: { slug: "delivery-e2e", name: "Delivery E2E" },
  });
  assert.equal(createdKnowledgeBase.statusCode, 201);
  const knowledgeBaseId = createdKnowledgeBase.json().id as string;

  const emptyCapabilities = await app.inject({
    method: "GET",
    url: `/v1/settings/capabilities?knowledge_base_id=${knowledgeBaseId}`,
    headers: authorization,
  });
  assert.equal(emptyCapabilities.statusCode, 200, emptyCapabilities.body);
  assert.equal(emptyCapabilities.json().retrieval.bm25, false);
  assert.equal(
    emptyCapabilities.json().unavailable_reasons.retrieval.bm25,
    "index_not_ready",
  );
  assert.deepEqual(emptyCapabilities.json().agent_routes, []);

  const boundary = "uveriq-delivery-e2e";
  const uploadRequest = {
    method: "POST" as const,
    url: `/v1/knowledge-bases/${knowledgeBaseId}/documents`,
    headers: {
      ...authorization,
      "content-type": `multipart/form-data; boundary=${boundary}`,
    },
    payload: multipart(boundary),
  };

  const uploaded = await app.inject(uploadRequest);
  assert.equal(uploaded.statusCode, 201, uploaded.body);
  const document = uploaded.json();
  assert.equal(document.status, "ready");
  assert.equal(document.job_status, "succeeded");
  assert.ok(document.projection_id);

  const retried = await app.inject(uploadRequest);
  assert.equal(retried.statusCode, 201, retried.body);
  assert.equal(retried.json().document_version_id, document.document_version_id);
  assert.equal(retried.json().source_file_id, document.source_file_id);
  assert.equal(retried.json().job_id, document.job_id);
  assert.equal(retried.json().projection_id, document.projection_id);

  const readyCapabilities = await app.inject({
    method: "GET",
    url: `/v1/settings/capabilities?knowledge_base_id=${knowledgeBaseId}`,
    headers: authorization,
  });
  assert.equal(readyCapabilities.statusCode, 200, readyCapabilities.body);
  assert.deepEqual(readyCapabilities.json().retrieval, {
    bm25: true,
    vector: false,
    rerank: false,
    graph: false,
    knowledge_vfs: false,
  });
  assert.deepEqual(readyCapabilities.json().agent_routes, ["fast"]);
  assert.equal(
    readyCapabilities.json().unavailable_reasons.retrieval.vector,
    "adapter_unavailable",
  );
  assert.equal(
    readyCapabilities.json().unavailable_reasons.retrieval.graph,
    "tool_unavailable",
  );

  const listed = await app.inject({
    method: "GET",
    url: `/v1/knowledge-bases/${knowledgeBaseId}/documents`,
    headers: authorization,
  });
  assert.equal(listed.statusCode, 200);
  assert.equal(listed.json().items.length, 1);

  const job = await app.inject({
    method: "GET",
    url: `/v1/jobs/${document.job_id}`,
    headers: authorization,
  });
  assert.equal(job.statusCode, 200);
  assert.equal(job.json().attempt_count, 1);

  const source = await app.inject({
    method: "GET",
    url: `/v1/source-files/${document.source_file_id}`,
    headers: authorization,
  });
  assert.equal(source.statusCode, 200);
  assert.match(source.body, /Canonical originals must remain available/);

  const search = await app.inject({
    method: "POST",
    url: `/v1/knowledge-bases/${knowledgeBaseId}/search`,
    headers: authorization,
    payload: { query: "canonical originals", route: "fast", limit: 5 },
  });
  assert.equal(search.statusCode, 200, search.body);
  assert.equal(search.json().results.length, 1);
  assert.ok(search.json().results[0].citation_ids.length >= 1);
  assert.ok(search.json().citations.length >= 1);
  assert.equal(search.json().source_files[0].id, document.source_file_id);

  const naturalLanguage = await app.inject({
    method: "POST",
    url: `/v1/knowledge-bases/${knowledgeBaseId}/search`,
    headers: authorization,
    payload: { query: "what must remain available for every citation", route: "fast", limit: 5 },
  });
  assert.equal(naturalLanguage.statusCode, 200, naturalLanguage.body);
  assert.ok(naturalLanguage.json().results.length >= 1);
  assert.equal(naturalLanguage.json().results[0].title, "Retention Policy");

  const noAnswer = await app.inject({
    method: "POST",
    url: `/v1/knowledge-bases/${knowledgeBaseId}/search`,
    headers: authorization,
    payload: { query: "quantum chromodynamics lattice gauge theory", route: "fast", limit: 5 },
  });
  assert.equal(noAnswer.statusCode, 200, noAnswer.body);
  assert.equal(noAnswer.json().results.length, 0);

  const datasetPath = path.resolve("tests/fixtures/evaluation/citation-baseline.json");
  const dataset = JSON.parse(readFileSync(datasetPath, "utf8")) as EvaluationDataset;
  const report = evaluateDataset(dataset, [
    { case_id: "retention-source", response: search.json() },
    { case_id: "natural-language-paraphrase", response: naturalLanguage.json() },
    { case_id: "no-answer-out-of-domain", response: noAnswer.json() },
    {
      case_id: "cross-tenant-isolation",
      response: {
        query: "canonical originals",
        results: [],
        citations: [],
        source_files: [],
        meta: search.json().meta,
      },
    },
  ]);
  assert.equal(report.passed, true, JSON.stringify(report));
  const reportDirectory = path.resolve(".runtime/test");
  mkdirSync(reportDirectory, { recursive: true });
  writeFileSync(
    path.join(reportDirectory, "evaluation-report.json"),
    `${JSON.stringify(report, null, 2)}\n`,
    "utf8",
  );

  const preview = await app.inject({
    method: "GET",
    url: `/v1/projections/${document.projection_id}/chunks`,
    headers: authorization,
  });
  assert.equal(preview.statusCode, 200, preview.body);
  assert.equal(preview.json().projection_id, document.projection_id);
  assert.ok(preview.json().chunks[0].spans.length >= 1);

  const isolated = await otherApp.inject({
    method: "GET",
    url: `/v1/knowledge-bases/${knowledgeBaseId}/documents`,
    headers: authorization,
  });
  assert.equal(isolated.statusCode, 404);

  const isolatedSearch = await otherApp.inject({
    method: "POST",
    url: `/v1/knowledge-bases/${knowledgeBaseId}/search`,
    headers: authorization,
    payload: { query: "canonical originals", route: "fast" },
  });
  assert.equal(isolatedSearch.statusCode, 404);

  const isolatedCapabilities = await otherApp.inject({
    method: "GET",
    url: `/v1/settings/capabilities?knowledge_base_id=${knowledgeBaseId}`,
    headers: authorization,
  });
  assert.equal(isolatedCapabilities.statusCode, 200, isolatedCapabilities.body);
  assert.equal(isolatedCapabilities.json().retrieval.bm25, false);
  assert.equal(
    isolatedCapabilities.json().unavailable_reasons.retrieval.bm25,
    "service_unavailable",
  );

  const rawSearch = await fetch(`${opensearchUrl}/uveriq-chunks-v1/_search`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ query: { match: { content: "canonical originals" } } }),
  });
  assert.equal(rawSearch.status, 200);
  const searchBody = (await rawSearch.json()) as { hits: { hits: unknown[] } };
  assert.ok(searchBody.hits.hits.length >= 1);
} finally {
  await Promise.all([app.close(), otherApp.close()]);
  await repository.close();
}
