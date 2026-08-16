import type {
  CapabilityUnavailableReason,
  PlatformCapabilities,
  RetrievalCapability,
  SearchRoute,
} from "@uveriq/contracts";

import type { RetrievalService } from "./search.js";

export type RuntimeCapabilities = PlatformCapabilities;

export interface CapabilityScope {
  readonly tenantId: string;
  readonly knowledgeBaseId?: string;
}

export interface CapabilityService {
  read(scope: CapabilityScope): Promise<RuntimeCapabilities>;
}

export interface CapabilityModels {
  readonly embedding: string | null;
  readonly rerank: string | null;
  readonly llm: string | null;
  readonly vision: string | null;
}

export interface CapabilityTooling {
  readonly graphConfigured: boolean;
  readonly vfsConfigured: boolean;
}

export class RuntimeCapabilityService implements CapabilityService {
  constructor(
    private readonly retrieval: RetrievalService | undefined,
    private readonly models: CapabilityModels,
    private readonly tooling: CapabilityTooling = { graphConfigured: false, vfsConfigured: false },
  ) {}

  async read(scope: CapabilityScope): Promise<RuntimeCapabilities> {
    let bm25 = false;
    let vector = false;
    let rerank = false;
    let bm25Reason: CapabilityUnavailableReason;
    let vectorReason: CapabilityUnavailableReason = "adapter_unavailable";
    let rerankReason: CapabilityUnavailableReason = "adapter_unavailable";

    if (!scope.knowledgeBaseId) {
      bm25Reason = "index_not_ready";
    } else if (!this.retrieval) {
      bm25Reason = "adapter_unavailable";
    } else {
      try {
        const capabilities = await this.retrieval.capabilities(
          scope.tenantId,
          scope.knowledgeBaseId,
        );
        bm25 = capabilities.retrieval.bm25;
        bm25Reason = capabilities.unavailable_reasons.retrieval.bm25 ?? "index_not_ready";
        vector = capabilities.retrieval.vector ?? false;
        rerank = capabilities.retrieval.rerank ?? false;
        vectorReason = capabilities.unavailable_reasons.retrieval.vector ?? "adapter_unavailable";
        rerankReason = capabilities.unavailable_reasons.retrieval.rerank ?? "adapter_unavailable";
      } catch {
        bm25Reason = "service_unavailable";
      }
    }

    const llmConfigured = this.models.llm !== null;
    const graphConfigured = this.tooling.graphConfigured;
    const vfsConfigured = this.tooling.vfsConfigured;
    const graph = graphConfigured && bm25;
    const knowledgeVfs = vfsConfigured && bm25;
    const graphReason: CapabilityUnavailableReason = !graphConfigured
      ? "tool_unavailable"
      : bm25
        ? "index_not_ready"
        : bm25Reason;
    const vfsReason: CapabilityUnavailableReason = !vfsConfigured
      ? "tool_unavailable"
      : bm25
        ? "index_not_ready"
        : bm25Reason;

    const retrievalReasons: Partial<
      Record<RetrievalCapability, CapabilityUnavailableReason>
    > = {};
    if (!bm25) retrievalReasons.bm25 = bm25Reason;
    if (!vector) retrievalReasons.vector = vectorReason;
    if (!rerank) retrievalReasons.rerank = rerankReason;
    if (!graph) retrievalReasons.graph = graphReason;
    if (!knowledgeVfs) retrievalReasons.knowledge_vfs = vfsReason;

    const fastRoute = bm25;
    const autoRoute = fastRoute && llmConfigured;
    const deepRoute = autoRoute && knowledgeVfs;

    const agentRoutes: SearchRoute[] = [];
    if (fastRoute) agentRoutes.push("fast");
    if (autoRoute) agentRoutes.push("auto");
    if (deepRoute) agentRoutes.push("deep");

    const agentRouteReasons: Record<string, CapabilityUnavailableReason> = {};
    if (!fastRoute) agentRouteReasons.fast = bm25Reason;
    if (!autoRoute) agentRouteReasons.auto = llmConfigured ? "disabled" : "adapter_unavailable";
    if (!deepRoute) {
      agentRouteReasons.deep = !autoRoute
        ? (agentRouteReasons.auto ?? "disabled")
        : "tool_unavailable";
    }

    return {
      retrieval: {
        bm25,
        vector,
        rerank,
        graph,
        knowledge_vfs: knowledgeVfs,
      },
      agent_routes: agentRoutes,
      models: this.models,
      scope: { knowledge_base_id: scope.knowledgeBaseId ?? null },
      unavailable_reasons: {
        retrieval: retrievalReasons,
        agent_routes: agentRouteReasons,
      },
    };
  }
}

export class StaticCapabilityService implements CapabilityService {
  constructor(private readonly capabilities: PlatformCapabilities) {}

  async read(scope: CapabilityScope): Promise<RuntimeCapabilities> {
    return {
      ...this.capabilities,
      scope: { knowledge_base_id: scope.knowledgeBaseId ?? null },
    };
  }
}
