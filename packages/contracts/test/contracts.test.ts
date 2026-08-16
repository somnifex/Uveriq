import assert from "node:assert/strict";
import test from "node:test";

import {
  contractVersion,
  healthDependencyNames,
  searchRoutes,
  type CapabilityUnavailableReason,
  type PlatformCapabilities,
  type SearchResponse,
  type ChunkPreviewResponse,
} from "../src/index.ts";

test("shared contracts expose their version", () => {
  assert.equal(contractVersion, "v1");
});

test("chunk preview keeps hierarchy and canonical spans explicit", () => {
  const preview = {
    projection_id: "projection-1",
    chunks: [
      {
        id: "chunk-1",
        ordinal: 0,
        kind: "child",
        parent_chunk_id: "parent-1",
        content: "canonical text",
        token_count: 2,
        spans: [
          {
            document_node_id: "node-1",
            start_char: 0,
            end_char: 14,
            source_location: { page: 1 },
          },
        ],
      },
    ],
  } satisfies ChunkPreviewResponse;

  assert.equal(preview.chunks[0]?.parent_chunk_id, "parent-1");
  assert.equal(preview.chunks[0]?.spans[0]?.source_location.page, 1);
});

test("health dependency names are stable and backend-neutral", () => {
  assert.deepEqual(healthDependencyNames, [
    "configuration",
    "postgresql",
    "opensearch",
    "object_storage",
  ]);
});

test("search response keeps results, citations, and source files distinct", () => {
  const response = {
    query: "retention policy",
    results: [
      {
        document_id: "document-1",
        document_version_id: "version-1",
        title: "Policy",
        score: 0.91,
        citation_ids: ["citation-1"],
        snippet: null,
      },
    ],
    citations: [
      {
        id: "citation-1",
        evidence_ids: ["evidence-1"],
        source_file_id: "source-1",
        quote: "Retain the original source.",
        page: 2,
        section: null,
        locator: {
          quality: "page",
          page: 2,
          bbox: [0, 0, 100, 20],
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
        filename: "policy.pdf",
        media_type: "application/pdf",
        byte_size: 1024,
        access_path: "/v1/source-files/source-1",
      },
    ],
    meta: {
      request_id: "request-1",
      route: "fast",
      duration_ms: 18,
      warnings: [],
      trace: [
        {
          tool: "hybrid_search",
          status: "succeeded",
          duration_ms: 10,
          result_count: 1,
          input_summary: "knowledge_base=fixture",
        },
      ],
    },
  } satisfies SearchResponse;

  assert.equal(response.results[0]?.document_id, "document-1");
  assert.equal(response.citations[0]?.evidence_ids[0], "evidence-1");
  assert.equal(response.source_files[0]?.id, "source-1");
  assert.deepEqual(searchRoutes, ["fast", "auto", "deep"]);
  assert.equal("reasoning" in response.meta.trace[0]!, false);
});

test("capabilities preserve boolean retrieval flags and safe unavailable reasons", () => {
  const reason: CapabilityUnavailableReason = "index_not_ready";
  const capabilities = {
    retrieval: {
      bm25: true,
      vector: false,
      rerank: false,
      graph: false,
      knowledge_vfs: false,
    },
    agent_routes: ["fast"],
    models: { embedding: null, rerank: null, llm: null, vision: null },
    scope: { knowledge_base_id: "knowledge-base-1" },
    unavailable_reasons: {
      retrieval: {
        vector: reason,
        rerank: "provider_unconfigured",
        graph: "tool_unavailable",
        knowledge_vfs: "disabled",
      },
      agent_routes: { auto: "tool_unavailable", deep: "tool_unavailable" },
    },
  } satisfies PlatformCapabilities;

  assert.equal(capabilities.retrieval.vector, false);
  assert.equal(capabilities.models.embedding, null);
  assert.equal(capabilities.scope.knowledge_base_id, "knowledge-base-1");
  assert.equal(capabilities.unavailable_reasons.retrieval.vector, "index_not_ready");
  assert.deepEqual(capabilities.agent_routes, ["fast"]);
});
