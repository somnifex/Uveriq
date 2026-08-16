import type {
  DocumentItem,
  DocumentListResponse,
  IngestionJobItem,
} from "@uveriq/contracts";

export interface UploadDocumentInput {
  readonly externalKey: string;
  readonly title: string;
  readonly filename: string;
  readonly mediaType: string;
  readonly content: Buffer;
}

export interface SourceFileContent {
  readonly content: Buffer;
  readonly mediaType: string;
  readonly disposition: string;
}

export class DocumentInputError extends Error {}
export class DocumentNotFoundError extends Error {}
export class DocumentServiceUnavailableError extends Error {}

export interface DocumentService {
  upload(tenantId: string, knowledgeBaseId: string, input: UploadDocumentInput): Promise<DocumentItem>;
  list(tenantId: string, knowledgeBaseId: string): Promise<DocumentListResponse>;
  getJob(tenantId: string, jobId: string): Promise<IngestionJobItem>;
  getSource(tenantId: string, sourceFileId: string): Promise<SourceFileContent>;
}

export class InternalDocumentService implements DocumentService {
  constructor(
    private readonly baseUrl: URL,
    private readonly token: string,
  ) {}

  async upload(
    tenantId: string,
    knowledgeBaseId: string,
    input: UploadDocumentInput,
  ): Promise<DocumentItem> {
    const query = new URLSearchParams({
      external_key: input.externalKey,
      title: input.title,
      filename: input.filename,
    });
    return this.json<DocumentItem>(
      `/internal/v1/knowledge-bases/${knowledgeBaseId}/documents?${query}`,
      tenantId,
      {
        method: "POST",
        headers: { "content-type": input.mediaType },
        body: Uint8Array.from(input.content).buffer,
        signal: AbortSignal.timeout(120_000),
      },
    );
  }

  list(tenantId: string, knowledgeBaseId: string): Promise<DocumentListResponse> {
    return this.json(`/internal/v1/knowledge-bases/${knowledgeBaseId}/documents`, tenantId);
  }

  getJob(tenantId: string, jobId: string): Promise<IngestionJobItem> {
    return this.json(`/internal/v1/jobs/${jobId}`, tenantId);
  }

  async getSource(tenantId: string, sourceFileId: string): Promise<SourceFileContent> {
    const response = await this.request(`/internal/v1/source-files/${sourceFileId}`, tenantId);
    return {
      content: Buffer.from(await response.arrayBuffer()),
      mediaType: response.headers.get("content-type") ?? "application/octet-stream",
      disposition: response.headers.get("content-disposition") ?? "attachment",
    };
  }

  private async json<T>(
    path: string,
    tenantId: string,
    init: RequestInit = {},
  ): Promise<T> {
    const response = await this.request(path, tenantId, init);
    return (await response.json()) as T;
  }

  private async request(
    path: string,
    tenantId: string,
    init: RequestInit = {},
  ): Promise<Response> {
    let response: Response;
    try {
      response = await fetch(new URL(path, this.baseUrl), {
        ...init,
        headers: {
          ...init.headers,
          authorization: `Bearer ${this.token}`,
          "x-tenant-id": tenantId,
        },
        signal: init.signal ?? AbortSignal.timeout(10_000),
      });
    } catch {
      throw new DocumentServiceUnavailableError("Document delivery is unavailable.");
    }
    if (response.ok) return response;
    if (response.status === 400) throw new DocumentInputError("Document input is invalid.");
    if (response.status === 404) throw new DocumentNotFoundError("Document resource is unavailable.");
    throw new DocumentServiceUnavailableError("Document delivery is unavailable.");
  }
}
