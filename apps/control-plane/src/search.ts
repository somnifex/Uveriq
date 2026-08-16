import type {
  CapabilityUnavailableReason,
  ChunkPreviewResponse,
  SearchResponse,
} from "@pi-rag/contracts";

import {
  DocumentInputError,
  DocumentNotFoundError,
  DocumentServiceUnavailableError,
} from "./documents.js";

export interface CandidateItem {
  readonly document_id: string;
  readonly document_version_id: string;
  readonly title: string;
  readonly score: number;
  readonly chunk_ids: readonly string[];
  readonly snippet: string;
}

export interface EvidenceItem {
  readonly evidence_id: string;
  readonly chunk_id: string;
  readonly document_id: string;
  readonly document_version_id: string;
  readonly source_file_id: string;
  readonly original_filename: string;
  readonly media_type: string;
  readonly byte_size: number;
  readonly quote: string;
  readonly page: number | null;
  readonly section: string | null;
}

export interface GraphCandidateItem {
  readonly relationship_id: string;
  readonly source_entity_id: string;
  readonly source_name: string;
  readonly target_entity_id: string;
  readonly target_name: string;
  readonly predicate: string;
  readonly confidence: number;
  readonly evidence_ids: readonly string[];
}

export interface InternalRetrievalCapabilities {
  readonly retrieval: {
    readonly bm25: boolean;
    readonly vector?: boolean;
    readonly rerank?: boolean;
  };
  readonly unavailable_reasons: {
    readonly retrieval: {
      readonly bm25?: "provider_unhealthy" | "index_not_ready";
      readonly vector?: CapabilityUnavailableReason;
      readonly rerank?: CapabilityUnavailableReason;
    };
  };
}

export interface RetrievalService {
  search(tenantId: string, knowledgeBaseId: string, query: string, limit: number): Promise<SearchResponse>;
  preview(tenantId: string, projectionId: string): Promise<ChunkPreviewResponse>;
  candidates(tenantId: string, knowledgeBaseId: string, query: string, limit: number): Promise<readonly CandidateItem[]>;
  evidence(tenantId: string, knowledgeBaseId: string, chunkIds: readonly string[]): Promise<readonly EvidenceItem[]>;
  graphSearch(
    tenantId: string,
    knowledgeBaseId: string,
    query: string,
    maxHops: number,
    limit: number,
  ): Promise<readonly GraphCandidateItem[]>;
  assemble(tenantId: string, knowledgeBaseId: string, query: string, candidates: readonly CandidateItem[]): Promise<SearchResponse>;
  capabilities(tenantId: string, knowledgeBaseId: string): Promise<InternalRetrievalCapabilities>;
}

export class InternalRetrievalService implements RetrievalService {
  constructor(
    private readonly baseUrl: URL,
    private readonly token: string,
  ) {}

  search(
    tenantId: string,
    knowledgeBaseId: string,
    query: string,
    limit: number,
  ): Promise<SearchResponse> {
    return this.json(`/internal/v1/knowledge-bases/${knowledgeBaseId}/search`, tenantId, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ query, limit }),
    });
  }

  preview(tenantId: string, projectionId: string): Promise<ChunkPreviewResponse> {
    return this.json(`/internal/v1/projections/${projectionId}/chunks`, tenantId);
  }

  async candidates(
    tenantId: string,
    knowledgeBaseId: string,
    query: string,
    limit: number,
  ): Promise<readonly CandidateItem[]> {
    const response = await this.json<{ items: readonly CandidateItem[] }>(
      `/internal/v1/knowledge-bases/${knowledgeBaseId}/tools/candidates`,
      tenantId,
      {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ query, limit }),
      },
    );
    return response.items;
  }

  async evidence(
    tenantId: string,
    knowledgeBaseId: string,
    chunkIds: readonly string[],
  ): Promise<readonly EvidenceItem[]> {
    const response = await this.json<{ items: readonly EvidenceItem[] }>(
      `/internal/v1/knowledge-bases/${knowledgeBaseId}/tools/evidence`,
      tenantId,
      {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ chunk_ids: chunkIds }),
      },
    );
    return response.items;
  }

  async graphSearch(
    tenantId: string,
    knowledgeBaseId: string,
    query: string,
    maxHops: number,
    limit: number,
  ): Promise<readonly GraphCandidateItem[]> {
    const response = await this.json<{ items: readonly GraphCandidateItem[] }>(
      `/internal/v1/knowledge-bases/${knowledgeBaseId}/tools/graph`,
      tenantId,
      {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ query, max_hops: maxHops, limit }),
      },
    );
    return response.items;
  }

  assemble(
    tenantId: string,
    knowledgeBaseId: string,
    query: string,
    candidates: readonly CandidateItem[],
  ): Promise<SearchResponse> {
    return this.json(`/internal/v1/knowledge-bases/${knowledgeBaseId}/search/assemble`, tenantId, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ query, candidates }),
    });
  }

  capabilities(tenantId: string, knowledgeBaseId: string): Promise<InternalRetrievalCapabilities> {
    return this.json(`/internal/v1/knowledge-bases/${knowledgeBaseId}/capabilities`, tenantId);
  }

  private async json<T>(path: string, tenantId: string, init: RequestInit = {}): Promise<T> {
    let response: Response;
    try {
      response = await fetch(new URL(path, this.baseUrl), {
        ...init,
        headers: {
          ...init.headers,
          authorization: `Bearer ${this.token}`,
          "x-tenant-id": tenantId,
        },
        signal: AbortSignal.timeout(30_000),
      });
    } catch {
      throw new DocumentServiceUnavailableError("Retrieval service is unavailable.");
    }
    if (response.ok) return (await response.json()) as T;
    if (response.status === 400 || response.status === 422) {
      throw new DocumentInputError("Search input is invalid.");
    }
    if (response.status === 404) {
      throw new DocumentNotFoundError("Retrieval resource is unavailable.");
    }
    throw new DocumentServiceUnavailableError("Retrieval service is unavailable.");
  }
}
