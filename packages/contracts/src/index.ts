export const contractVersion = "v1" as const;

export type ContractVersion = typeof contractVersion;

export const searchRoutes = ["fast", "auto", "deep"] as const;
export type SearchRoute = (typeof searchRoutes)[number];

export type SearchTraceStatus = "succeeded" | "degraded" | "failed";

export interface SearchResult {
  readonly document_id: string;
  readonly document_version_id: string;
  readonly title: string;
  readonly score: number;
  readonly citation_ids: readonly string[];
  readonly snippet: string | null;
}

export interface CitationLocator {
  readonly quality: "page" | "line" | "section" | "unavailable";
  readonly page: number | null;
  readonly bbox: readonly number[] | null;
  readonly line_start: number | null;
  readonly line_end: number | null;
  readonly section: string | null;
}

export interface Citation {
  readonly id: string;
  readonly evidence_ids: readonly string[];
  readonly source_file_id: string;
  readonly quote: string;
  readonly page: number | null;
  readonly section: string | null;
  readonly locator: CitationLocator | null;
}

export interface SourceFileDescriptor {
  readonly id: string;
  readonly document_version_id: string;
  readonly filename: string;
  readonly media_type: string;
  readonly byte_size: number;
  readonly access_path: string;
}

export interface SearchTraceStep {
  readonly tool: string;
  readonly status: SearchTraceStatus;
  readonly duration_ms: number;
  readonly result_count: number;
  readonly input_summary: string;
}

export interface SearchMeta {
  readonly request_id: string;
  readonly route: SearchRoute;
  readonly duration_ms: number;
  readonly warnings: readonly string[];
  readonly trace: readonly SearchTraceStep[];
}

export interface SearchResponse {
  readonly query: string;
  readonly results: readonly SearchResult[];
  readonly citations: readonly Citation[];
  readonly source_files: readonly SourceFileDescriptor[];
  readonly meta: SearchMeta;
}

export interface SearchRequest {
  readonly query: string;
  readonly route?: SearchRoute;
  readonly limit?: number;
}

export type ChunkKind = "leaf" | "parent" | "child";

export interface ChunkPreviewSpan {
  readonly document_node_id: string;
  readonly start_char: number;
  readonly end_char: number;
  readonly source_location: Readonly<Record<string, unknown>>;
}

export interface ChunkPreviewItem {
  readonly id: string;
  readonly ordinal: number;
  readonly kind: ChunkKind;
  readonly parent_chunk_id: string | null;
  readonly content: string;
  readonly token_count: number;
  readonly spans: readonly ChunkPreviewSpan[];
}

export interface ChunkPreviewResponse {
  readonly projection_id: string;
  readonly chunks: readonly ChunkPreviewItem[];
}


export const healthDependencyNames = [
  "configuration",
  "postgresql",
  "opensearch",
  "object_storage",
] as const;

export type HealthDependencyName = (typeof healthDependencyNames)[number];
export type HealthDependencyStatus = "ready" | "unavailable" | "not_checked";
export type HealthFailureCode =
  | "connection_failed"
  | "invalid_configuration"
  | "invalid_response"
  | "timeout";

export interface HealthDependencyResult {
  readonly status: HealthDependencyStatus;
  readonly code?: HealthFailureCode;
}

export interface PlatformHealthResponse {
  readonly status: "ready" | "degraded";
  readonly dependencies: Record<HealthDependencyName, HealthDependencyResult>;
}

export interface KnowledgeBaseItem {
  readonly id: string;
  readonly slug: string;
  readonly name: string;
  readonly created_at: string;
}

export interface KnowledgeBaseListResponse {
  readonly items: readonly KnowledgeBaseItem[];
}

export interface CreateKnowledgeBaseRequest {
  readonly slug: string;
  readonly name: string;
}

export type DeliveryStatus = "pending" | "processing" | "ready" | "failed";
export type IngestionJobStatus =
  | "queued"
  | "running"
  | "retryable"
  | "failed"
  | "succeeded";

export interface DocumentItem {
  readonly document_id: string;
  readonly document_version_id: string;
  readonly source_file_id: string;
  readonly external_key: string;
  readonly title: string;
  readonly version_number: number;
  readonly filename: string;
  readonly media_type: string;
  readonly byte_size: number;
  readonly status: DeliveryStatus;
  readonly job_id: string | null;
  readonly job_status: IngestionJobStatus | null;
  readonly projection_id: string | null;
  readonly created_at: string;
}

export interface DocumentListResponse {
  readonly items: readonly DocumentItem[];
}

export interface IngestionJobItem {
  readonly id: string;
  readonly source_file_id: string;
  readonly stage: string;
  readonly processor_name: string;
  readonly processor_version: string;
  readonly status: IngestionJobStatus;
  readonly attempt_count: number;
  readonly max_attempts: number;
  readonly next_attempt_at: string | null;
  readonly lease_expires_at: string | null;
  readonly started_at: string | null;
  readonly finished_at: string | null;
  readonly last_error_code: string | null;
  readonly output_canonical_document_id: string | null;
  readonly created_at: string;
  readonly updated_at: string;
}

export type RetrievalCapability = "bm25" | "vector" | "rerank" | "graph" | "knowledge_vfs";

export type CapabilityUnavailableReason =
  | "service_unavailable"
  | "adapter_unavailable"
  | "provider_unconfigured"
  | "provider_unhealthy"
  | "index_not_ready"
  | "tool_unavailable"
  | "migration_pending"
  | "disabled";

export interface PlatformCapabilities {
  readonly retrieval: {
    readonly bm25: boolean;
    readonly vector: boolean;
    readonly rerank: boolean;
    readonly graph: boolean;
    readonly knowledge_vfs: boolean;
  };
  readonly agent_routes: readonly SearchRoute[];
  readonly models: {
    readonly embedding: string | null;
    readonly rerank: string | null;
    readonly llm: string | null;
    readonly vision: string | null;
  };
  readonly scope: {
    readonly knowledge_base_id: string | null;
  };
  readonly unavailable_reasons: {
    readonly retrieval: Partial<Record<RetrievalCapability, CapabilityUnavailableReason>>;
    readonly agent_routes: Partial<Record<SearchRoute, CapabilityUnavailableReason>>;
  };
}

export interface ApiErrorResponse {
  readonly error: {
    readonly code: string;
    readonly message: string;
  };
}
