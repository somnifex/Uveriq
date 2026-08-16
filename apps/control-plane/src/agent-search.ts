import type { StreamFn } from "@earendil-works/pi-agent-core";
import { streamSimple } from "@earendil-works/pi-ai/api/openai-completions";
import type { Model } from "@earendil-works/pi-ai";

import type { AppConfig } from "./config.js";
import { KnowledgeVfs } from "./knowledge-vfs.js";
import { PostgresKnowledgeVfsStore } from "./knowledge-vfs-postgres.js";
import { createKnowledgeVfsPiTools } from "./knowledge-vfs-pi.js";
import { PiRetrievalRuntime, type PiRoute, type PiRunResult } from "./pi-runtime.js";
import type { RetrievalService } from "./search.js";

export interface AgentSearchRuntime {
  run(input: {
    readonly query: string;
    readonly route: Exclude<PiRoute, "fast">;
    readonly tenantId: string;
    readonly knowledgeBaseId: string;
  }): Promise<PiRunResult>;
}

export function createPiSearchRuntime(
  config: AppConfig,
  retrieval: RetrievalService,
): AgentSearchRuntime {
  const model: Model<"openai-completions"> = {
    id: config.llm.model,
    name: config.llm.model,
    api: "openai-completions",
    provider: "openai",
    baseUrl: config.llm.baseUrl.toString(),
    reasoning: false,
    input: ["text"],
    cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
    contextWindow: 128_000,
    maxTokens: 4_096,
  };
  const streamFn: StreamFn = (selected, context, options) =>
    streamSimple(selected as Model<"openai-completions">, context, {
      ...options,
      apiKey: config.llm.apiKey.reveal(),
    });
  const vfs = new KnowledgeVfs(
    new PostgresKnowledgeVfsStore(config.databaseUrl.reveal()),
  );
  const runtime = new PiRetrievalRuntime({
    model,
    streamFn,
    tools: {
      hybridSearch: async (arguments_, scope) => {
        const items = await retrieval.candidates(
          scope.tenantId,
          scope.knowledgeBaseId,
          String(arguments_.query ?? ""),
          Number(arguments_.limit ?? 10),
        );
        return { data: { items }, resultCount: items.length, candidates: items };
      },
      readEvidence: async (arguments_, scope) => {
        const chunkIds = Array.isArray(arguments_.chunk_ids)
          ? arguments_.chunk_ids.map(String)
          : [];
        const items = await retrieval.evidence(
          scope.tenantId,
          scope.knowledgeBaseId,
          chunkIds,
        );
        return {
          data: { items },
          resultCount: items.length,
          selectedChunkIds: chunkIds,
        };
      },
      deepSearch: async (arguments_, scope) => {
        const items = await retrieval.candidates(
          scope.tenantId,
          scope.knowledgeBaseId,
          String(arguments_.query ?? ""),
          Math.min(50, Math.max(10, Number(arguments_.limit ?? 20))),
        );
        return { data: { items }, resultCount: items.length, candidates: items };
      },
      graphSearch: async (arguments_, scope) => {
        const items = await retrieval.graphSearch(
          scope.tenantId,
          scope.knowledgeBaseId,
          String(arguments_.query ?? ""),
          Number(arguments_.max_hops ?? 2),
          Number(arguments_.limit ?? 20),
        );
        return { data: { items }, resultCount: items.length };
      },
      knowledgeVfs: createKnowledgeVfsPiTools(vfs),
    },
  });
  return {
    run: ({ query, route, tenantId, knowledgeBaseId }) =>
      runtime.run({
        query,
        route,
        scope: { tenantId, knowledgeBaseId },
      }),
  };
}
