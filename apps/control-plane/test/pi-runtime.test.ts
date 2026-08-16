import assert from "node:assert/strict";
import test from "node:test";

import {
  createModels,
  fauxAssistantMessage,
  fauxProvider,
  fauxToolCall,
} from "@earendil-works/pi-ai";

import {
  PiRetrievalRuntime,
  piRoutePolicies,
  type PiRetrievalTools,
  type PiScope,
  type PiToolHandler,
} from "../src/pi-runtime.js";

function createFauxRuntime(
  handlers: PiRetrievalTools,
  timeoutMs?: number,
) {
  const faux = fauxProvider();
  const models = createModels();
  models.setProvider(faux.provider);
  return {
    faux,
    runtime: new PiRetrievalRuntime({
      model: faux.getModel(),
      streamFn: models.streamSimple.bind(models),
      tools: handlers,
      ...(timeoutMs === undefined
        ? {}
        : { tighterPolicies: { fast: { timeoutMs } } }),
    }),
  };
}

test("official Pi loop runs scoped retrieval and evidence tools", async () => {
  const expectedScope: PiScope = {
    tenantId: "tenant-a",
    knowledgeBaseId: "kb-a",
  };
  const calls: Array<{
    tool: string;
    arguments_: Readonly<Record<string, unknown>>;
    scope: PiScope;
  }> = [];
  const { faux, runtime } = createFauxRuntime({
    hybridSearch: async (arguments_, scope) => {
      calls.push({ tool: "hybrid_search", arguments_, scope });
      return { data: { chunk_ids: ["chunk-1"] }, resultCount: 1 };
    },
    readEvidence: async (arguments_, scope) => {
      calls.push({ tool: "evidence_read", arguments_, scope });
      return { data: { citations: [{ evidence_id: "evidence-1" }] }, resultCount: 1 };
    },
  });
  faux.setResponses([
    fauxAssistantMessage(fauxToolCall("hybrid_search", { query: "retention", limit: 5 }), {
      stopReason: "toolUse",
    }),
    fauxAssistantMessage(fauxToolCall("evidence_read", { chunk_ids: ["chunk-1"] }), {
      stopReason: "toolUse",
    }),
    fauxAssistantMessage("Grounded answer with citation evidence-1."),
  ]);

  const result = await runtime.run({
    query: "What is the retention policy?",
    route: "auto",
    scope: expectedScope,
  });

  assert.equal(result.finalText, "Grounded answer with citation evidence-1.");
  assert.equal(result.stopReason, "completed");
  assert.equal(result.turns, 3);
  assert.equal(result.toolCalls, 2);
  assert.deepEqual(
    calls.map(({ tool, scope }) => ({ tool, scope })),
    [
      { tool: "hybrid_search", scope: expectedScope },
      { tool: "evidence_read", scope: expectedScope },
    ],
  );
  for (const call of calls) {
    assert.equal("tenantId" in call.arguments_, false);
    assert.equal("knowledgeBaseId" in call.arguments_, false);
  }
  assert.deepEqual(
    result.trace.map(({ tool, status, resultCount }) => ({ tool, status, resultCount })),
    [
      { tool: "hybrid_search", status: "succeeded", resultCount: 1 },
      { tool: "evidence_read", status: "succeeded", resultCount: 1 },
    ],
  );
  for (const step of result.trace) {
    assert.deepEqual(Object.keys(step).sort(), ["durationMs", "resultCount", "status", "tool"]);
  }
});

test("FAST route blocks tool work after its external call budget", async () => {
  let executions = 0;
  const handler: PiToolHandler = async () => {
    executions += 1;
    return { data: { found: true }, resultCount: 1 };
  };
  const { faux, runtime } = createFauxRuntime({
    hybridSearch: handler,
    readEvidence: handler,
  });
  faux.setResponses([
    fauxAssistantMessage(fauxToolCall("hybrid_search", { query: "one" }), {
      stopReason: "toolUse",
    }),
    fauxAssistantMessage(fauxToolCall("evidence_read", { chunk_ids: ["chunk-1"] }), {
      stopReason: "toolUse",
    }),
    fauxAssistantMessage(fauxToolCall("hybrid_search", { query: "three" }), {
      stopReason: "toolUse",
    }),
    fauxAssistantMessage("This response must not be reached."),
  ]);

  const result = await runtime.run({
    query: "budget test",
    route: "fast",
    scope: { tenantId: "tenant-a", knowledgeBaseId: "kb-a" },
  });

  assert.equal(executions, 2);
  assert.equal(result.toolCalls, 2);
  assert.equal(result.turns, 3);
  assert.equal(result.stopReason, "tool_budget");
  assert.deepEqual(
    result.trace.map(({ status }) => status),
    ["succeeded", "succeeded", "blocked"],
  );
  assert.equal(faux.getPendingResponseCount(), 1);
});

test("tool result byte budget replaces oversized bodies with a safe trace", async () => {
  const { faux, runtime } = createFauxRuntime({
    hybridSearch: async () => ({
      data: { body: "x".repeat(piRoutePolicies.fast.maxToolResultBytes + 1) },
      resultCount: 1,
    }),
    readEvidence: async () => ({ data: {}, resultCount: 0 }),
  });
  faux.setResponses([
    fauxAssistantMessage(fauxToolCall("hybrid_search", { query: "large" }), {
      stopReason: "toolUse",
    }),
    fauxAssistantMessage("No bounded evidence was returned."),
  ]);

  const result = await runtime.run({
    query: "large result",
    route: "fast",
    scope: { tenantId: "tenant-a", knowledgeBaseId: "kb-a" },
  });

  assert.equal(result.finalText, "No bounded evidence was returned.");
  assert.deepEqual(result.trace[0], {
    tool: "hybrid_search",
    status: "blocked",
    durationMs: result.trace[0]?.durationMs,
    resultCount: 0,
  });
});

test("elapsed-time budget releases a tool that ignores cancellation", async () => {
  const { faux, runtime } = createFauxRuntime(
    {
      hybridSearch: () => new Promise(() => undefined),
      readEvidence: async () => ({ data: {}, resultCount: 0 }),
    },
    10,
  );
  faux.setResponses([
    fauxAssistantMessage(fauxToolCall("hybrid_search", { query: "stalled" }), {
      stopReason: "toolUse",
    }),
  ]);

  const started = performance.now();
  const result = await runtime.run({
    query: "stalled",
    route: "fast",
    scope: { tenantId: "tenant-a", knowledgeBaseId: "kb-a" },
  });

  assert.equal(result.stopReason, "timeout");
  assert.equal(result.toolCalls, 1);
  assert.equal(result.trace[0]?.status, "blocked");
  assert.ok(performance.now() - started < 1_000);
});

test("deep retrieval tool is available only outside FAST", async () => {
  let deepExecutions = 0;
  const { faux, runtime } = createFauxRuntime({
    hybridSearch: async () => ({ data: {}, resultCount: 0 }),
    readEvidence: async () => ({ data: {}, resultCount: 0 }),
    deepSearch: async () => {
      deepExecutions += 1;
      return { data: { chunk_ids: ["chunk-deep"] }, resultCount: 1 };
    },
  });
  faux.setResponses([
    fauxAssistantMessage(fauxToolCall("deep_search", { query: "unresolved" }), {
      stopReason: "toolUse",
    }),
    fauxAssistantMessage("Deep result."),
  ]);

  const result = await runtime.run({
    query: "unresolved",
    route: "deep",
    scope: { tenantId: "tenant-a", knowledgeBaseId: "kb-a" },
  });

  assert.equal(deepExecutions, 1);
  assert.equal(result.finalText, "Deep result.");
  assert.equal(result.trace[0]?.tool, "deep_search");
});

test("Knowledge VFS tools are scoped to AUTO and DEEP routes", async () => {
  const calls: Array<{
    arguments_: Readonly<Record<string, unknown>>;
    scope: PiScope;
  }> = [];
  const list: PiToolHandler = async (arguments_, scope) => {
    calls.push({ arguments_, scope });
    return { data: { entries: [] }, resultCount: 0 };
  };
  const unused: PiToolHandler = async () => ({ data: {}, resultCount: 0 });
  const handlers: PiRetrievalTools = {
    hybridSearch: unused,
    readEvidence: unused,
    knowledgeVfs: { list, find: unused, grep: unused, read: unused, inspect: unused },
  };
  const fast = createFauxRuntime(handlers);
  let fastToolNames: string[] = [];
  fast.faux.setResponses([
    (context) => {
      fastToolNames = context.tools?.map(({ name }) => name) ?? [];
      return fauxAssistantMessage("Fast answer.");
    },
  ]);
  await fast.runtime.run({
    query: "fast",
    route: "fast",
    scope: { tenantId: "tenant-a", knowledgeBaseId: "kb-a" },
  });

  const auto = createFauxRuntime(handlers);
  let autoToolNames: string[] = [];
  auto.faux.setResponses([
    (context) => {
      autoToolNames = context.tools?.map(({ name }) => name) ?? [];
      return fauxAssistantMessage(fauxToolCall("kb_list", { path: "/" }), {
        stopReason: "toolUse",
      });
    },
    fauxAssistantMessage("Slow path complete."),
  ]);
  await auto.runtime.run({
    query: "slow",
    route: "auto",
    scope: { tenantId: "tenant-a", knowledgeBaseId: "kb-a" },
  });

  assert.equal(fastToolNames.some((name) => name.startsWith("kb_")), false);
  assert.deepEqual(
    autoToolNames.filter((name) => name.startsWith("kb_")).sort(),
    ["kb_find", "kb_grep", "kb_inspect", "kb_list", "kb_read"],
  );
  assert.deepEqual(calls, [
    {
      arguments_: { path: "/" },
      scope: { tenantId: "tenant-a", knowledgeBaseId: "kb-a" },
    },
  ]);
});

test("graph search is bounded, externally scoped, and unavailable to FAST", async () => {
  const calls: Array<{
    arguments_: Readonly<Record<string, unknown>>;
    scope: PiScope;
  }> = [];
  const unused: PiToolHandler = async () => ({ data: {}, resultCount: 0 });
  const handlers: PiRetrievalTools = {
    hybridSearch: unused,
    readEvidence: unused,
    graphSearch: async (arguments_, scope) => {
      calls.push({ arguments_, scope });
      return { data: { relationships: [] }, resultCount: 0 };
    },
  };
  const fast = createFauxRuntime(handlers);
  let fastTools: string[] = [];
  fast.faux.setResponses([
    (context) => {
      fastTools = context.tools?.map(({ name }) => name) ?? [];
      return fauxAssistantMessage("Fast answer.");
    },
  ]);
  await fast.runtime.run({
    query: "fast",
    route: "fast",
    scope: { tenantId: "tenant-a", knowledgeBaseId: "kb-a" },
  });

  const deep = createFauxRuntime(handlers);
  deep.faux.setResponses([
    fauxAssistantMessage(
      fauxToolCall("graph_search", {
        query: "policy owner",
        max_hops: 2,
        limit: 10,
        tenantId: "attacker",
      }),
      { stopReason: "toolUse" },
    ),
    fauxAssistantMessage("Graph path complete."),
  ]);
  await deep.runtime.run({
    query: "policy owner",
    route: "deep",
    scope: { tenantId: "tenant-a", knowledgeBaseId: "kb-a" },
  });

  assert.equal(fastTools.includes("graph_search"), false);
  assert.deepEqual(calls, [
    {
      arguments_: {
        query: "policy owner",
        max_hops: 2,
        limit: 10,
        tenantId: "attacker",
      },
      scope: { tenantId: "tenant-a", knowledgeBaseId: "kb-a" },
    },
  ]);
});

test("Pi selection derives from evidence_read chunk ids intersected with candidates", async () => {
  const { faux, runtime } = createFauxRuntime({
    hybridSearch: async () => ({
      data: { items: [] },
      resultCount: 2,
      candidates: [
        {
          document_id: "document-1",
          document_version_id: "version-1",
          title: "Policy",
          score: 1,
          chunk_ids: ["chunk-1", "chunk-2"],
          snippet: "canonical evidence",
        },
        {
          document_id: "document-2",
          document_version_id: "version-2",
          title: "Other",
          score: 0.5,
          chunk_ids: ["chunk-3"],
          snippet: "unrelated",
        },
      ],
    }),
    readEvidence: async (arguments_) => ({
      data: { items: [] },
      resultCount: 1,
      selectedChunkIds: Array.isArray(arguments_.chunk_ids)
        ? arguments_.chunk_ids.map(String)
        : [],
    }),
  });
  faux.setResponses([
    fauxAssistantMessage(fauxToolCall("hybrid_search", { query: "retention" }), {
      stopReason: "toolUse",
    }),
    fauxAssistantMessage(
      fauxToolCall("evidence_read", { chunk_ids: ["chunk-1", "chunk-3"] }),
      { stopReason: "toolUse" },
    ),
    fauxAssistantMessage("Selected evidence."),
  ]);

  const result = await runtime.run({
    query: "retention",
    route: "auto",
    scope: { tenantId: "tenant-a", knowledgeBaseId: "kb-a" },
  });

  assert.deepEqual(
    result.selection.map(({ document_id }) => document_id),
    ["document-1", "document-2"],
  );
  assert.equal("finalText" in result, true);
});

test("cumulative result-byte budget blocks additional tool results", async () => {
  const chunk = "x".repeat(100_000);
  const { faux, runtime } = createFauxRuntime({
    hybridSearch: async () => ({ data: { body: chunk }, resultCount: 1 }),
    readEvidence: async () => ({ data: {}, resultCount: 0 }),
  });
  faux.setResponses([
    fauxAssistantMessage(fauxToolCall("hybrid_search", { query: "one" }), {
      stopReason: "toolUse",
    }),
    fauxAssistantMessage(fauxToolCall("hybrid_search", { query: "two" }), {
      stopReason: "toolUse",
    }),
    fauxAssistantMessage(fauxToolCall("hybrid_search", { query: "three" }), {
      stopReason: "toolUse",
    }),
    fauxAssistantMessage("Three results should exceed the cumulative budget."),
  ]);

  const result = await runtime.run({
    query: "cumulative budget",
    route: "auto",
    scope: { tenantId: "tenant-a", knowledgeBaseId: "kb-a" },
  });

  assert.deepEqual(
    result.trace.map(({ status }) => status),
    ["succeeded", "succeeded", "blocked"],
  );
});

test("every route defines hard turn, tool, time, and result-size limits", () => {
  for (const route of ["fast", "auto", "deep"] as const) {
    const policy = piRoutePolicies[route];
    assert.ok(policy.maxTurns > 0);
    assert.ok(policy.maxToolCalls > 0);
    assert.ok(policy.timeoutMs > 0);
    assert.ok(policy.maxToolResultBytes > 0);
  }
  assert.ok(piRoutePolicies.fast.maxTurns < piRoutePolicies.auto.maxTurns);
  assert.ok(piRoutePolicies.auto.maxTurns < piRoutePolicies.deep.maxTurns);
});
