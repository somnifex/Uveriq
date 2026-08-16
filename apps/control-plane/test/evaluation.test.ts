import assert from "node:assert/strict";
import test from "node:test";

import type { SearchResponse } from "@uveriq/contracts";

import { evaluateDataset, type EvaluationDataset } from "../src/evaluation.js";

const dataset: EvaluationDataset = {
  version: 1,
  name: "unit",
  cases: [
    {
      id: "policy",
      query: "canonical originals",
      route: "fast",
      expected_titles: ["Policy"],
      required_quote_terms: ["canonical", "original"],
      minimum_document_recall: 1,
      minimum_citation_coverage: 1,
      minimum_citation_correctness: 1,
      maximum_latency_ms: 100,
      maximum_tool_calls: 2,
    },
  ],
};

function response(overrides: Partial<SearchResponse> = {}): SearchResponse {
  return {
    query: "canonical originals",
    results: [
      {
        document_id: "document-1",
        document_version_id: "version-1",
        title: "Policy",
        score: 1,
        citation_ids: ["citation-1"],
        snippet: null,
      },
    ],
    citations: [
      {
        id: "citation-1",
        evidence_ids: ["evidence-1"],
        source_file_id: "source-1",
        quote: "Canonical original source.",
        page: null,
        section: null,
        locator: {
          quality: "line",
          page: null,
          bbox: null,
          line_start: 1,
          line_end: 2,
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
      duration_ms: 10,
      warnings: [],
      trace: [
        { tool: "bm25_search", status: "succeeded", duration_ms: 5, result_count: 1, input_summary: "limit=10" },
        { tool: "evidence_read", status: "succeeded", duration_ms: 5, result_count: 1, input_summary: "documents=1" },
      ],
    },
    ...overrides,
  };
}

test("evaluation reports perfect grounded retrieval without storing response bodies", () => {
  const report = evaluateDataset(dataset, [{ case_id: "policy", response: response() }]);

  assert.equal(report.passed, true);
  assert.deepEqual(report.aggregate, {
    document_recall: 1,
    citation_coverage: 1,
    citation_correctness: 1,
    latency_p50_ms: 10,
    latency_p95_ms: 10,
    tool_budget_compliance: 1,
  });
  assert.equal(JSON.stringify(report).includes("Canonical original source"), false);
});

test("evaluation fails broken provenance and exhausted budgets", () => {
  const broken = response({
    citations: [
      {
        id: "citation-1",
        evidence_ids: [],
        source_file_id: "missing-source",
        quote: "",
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
    meta: {
      ...response().meta,
      duration_ms: 101,
      trace: [...response().meta.trace, response().meta.trace[0]!],
    },
  });

  const report = evaluateDataset(dataset, [{ case_id: "policy", response: broken }]);

  assert.equal(report.passed, false);
  assert.equal(report.cases[0]?.citation_correctness, 0);
  assert.equal(report.cases[0]?.required_terms_found, false);
  assert.equal(report.cases[0]?.tool_budget_compliant, false);
});

const noAnswerDataset: EvaluationDataset = {
  version: 1,
  name: "no-answer",
  cases: [
    {
      id: "no-answer",
      query: "quantum chromodynamics",
      route: "fast",
      expected_titles: [],
      required_quote_terms: [],
      minimum_document_recall: 1,
      minimum_citation_coverage: 1,
      minimum_citation_correctness: 1,
      maximum_latency_ms: 100,
      maximum_tool_calls: 2,
      expected_no_results: true,
    },
  ],
};

test("evaluation passes a true no-answer case with zero results and citations", () => {
  const empty: SearchResponse = {
    query: "quantum chromodynamics",
    results: [],
    citations: [],
    source_files: [],
    meta: {
      request_id: "r",
      route: "fast",
      duration_ms: 5,
      warnings: [],
      trace: [],
    },
  };
  const report = evaluateDataset(noAnswerDataset, [{ case_id: "no-answer", response: empty }]);
  assert.equal(report.passed, true);
  assert.equal(report.cases[0]?.document_recall, 1);
  assert.equal(report.cases[0]?.citation_coverage, 1);
});

test("evaluation fails a no-answer case when results are returned", () => {
  const report = evaluateDataset(noAnswerDataset, [
    { case_id: "no-answer", response: response({ query: "quantum chromodynamics" }) },
  ]);
  assert.equal(report.passed, false);
});

const isolationDataset: EvaluationDataset = {
  version: 1,
  name: "isolation",
  cases: [
    {
      id: "isolation",
      query: "canonical originals",
      route: "fast",
      expected_titles: [],
      required_quote_terms: [],
      minimum_document_recall: 1,
      minimum_citation_coverage: 1,
      minimum_citation_correctness: 1,
      maximum_latency_ms: 100,
      maximum_tool_calls: 2,
      forbidden_titles: ["Policy"],
      expected_no_results: true,
    },
  ],
};

test("evaluation fails when a forbidden tenant title leaks into the results", () => {
  const report = evaluateDataset(isolationDataset, [
    { case_id: "isolation", response: response() },
  ]);
  assert.equal(report.passed, false);
});
