export interface KnowledgeVfsScope {
  readonly tenantId: string;
  readonly knowledgeBaseId: string;
}

export type KnowledgeVfsEntryKind = "directory" | "document" | "canonical" | "node";

export interface KnowledgeVfsEntry {
  readonly path: string;
  readonly name: string;
  readonly kind: KnowledgeVfsEntryKind;
}

export interface KnowledgeVfsDocument {
  readonly documentId: string;
  readonly title: string;
}

export interface KnowledgeVfsCanonicalDocument {
  readonly documentId: string;
  readonly title: string;
  readonly canonicalDocumentId: string;
  readonly documentVersionId: string;
  readonly versionNumber: number;
  readonly canonicalFormat: string;
  readonly schemaVersion: string;
  readonly parserName: string;
  readonly parserVersion: string;
  readonly sourceFileId: string;
  readonly originalFilename: string;
  readonly mediaType: string;
  readonly byteSize: number;
  readonly nodeCount: number;
}

export interface KnowledgeVfsNode {
  readonly documentId: string;
  readonly documentVersionId: string;
  readonly title: string;
  readonly canonicalDocumentId: string;
  readonly nodeId: string;
  readonly ordinal: number;
  readonly kind: string;
  readonly content: string;
  readonly sourceLocation: Readonly<Record<string, unknown>>;
}

export interface KnowledgeVfsGrepMatch {
  readonly node: KnowledgeVfsNode;
  readonly matchOffset: number;
}

export interface KnowledgeVfsStore {
  listDocuments(
    scope: KnowledgeVfsScope,
    limit: number,
  ): Promise<readonly KnowledgeVfsDocument[]>;
  getDocument(
    scope: KnowledgeVfsScope,
    documentId: string,
  ): Promise<KnowledgeVfsDocument | undefined>;
  listCanonicalDocuments(
    scope: KnowledgeVfsScope,
    documentId: string,
    limit: number,
  ): Promise<readonly KnowledgeVfsCanonicalDocument[]>;
  getCanonicalDocument(
    scope: KnowledgeVfsScope,
    documentId: string,
    canonicalDocumentId: string,
  ): Promise<KnowledgeVfsCanonicalDocument | undefined>;
  listNodes(
    scope: KnowledgeVfsScope,
    documentId: string,
    canonicalDocumentId: string,
    limit: number,
  ): Promise<readonly KnowledgeVfsNode[]>;
  getNode(
    scope: KnowledgeVfsScope,
    documentId: string,
    canonicalDocumentId: string,
    ordinal: number,
  ): Promise<KnowledgeVfsNode | undefined>;
  find(
    scope: KnowledgeVfsScope,
    query: string,
    limit: number,
  ): Promise<readonly KnowledgeVfsCanonicalDocument[]>;
  grep(
    scope: KnowledgeVfsScope,
    query: string,
    limit: number,
  ): Promise<readonly KnowledgeVfsGrepMatch[]>;
  resolveChunkIds(
    scope: KnowledgeVfsScope,
    nodeIds: readonly string[],
  ): Promise<readonly { nodeId: string; chunkId: string }[]>;
}

export class KnowledgeVfsError extends Error {
  constructor(
    readonly code: "invalid_path" | "invalid_request" | "unavailable",
    message: string,
  ) {
    super(message);
  }
}

export interface KnowledgeVfsListResult {
  readonly path: string;
  readonly entries: readonly KnowledgeVfsEntry[];
  readonly truncated: boolean;
}

export interface KnowledgeVfsFindResult {
  readonly entries: readonly KnowledgeVfsEntry[];
  readonly truncated: boolean;
}

export interface KnowledgeVfsGrepResult {
  readonly matches: readonly {
    path: string;
    documentId: string;
    documentVersionId: string;
    title: string;
    nodeId: string;
    chunkIds: readonly string[];
    matchOffset: number;
    snippet: string;
    sourceLocation: Readonly<Record<string, unknown>>;
  }[];
  readonly truncated: boolean;
}

export interface KnowledgeVfsReadResult {
  readonly path: string;
  readonly documentId: string;
  readonly documentVersionId: string;
  readonly title: string;
  readonly canonicalDocumentId: string;
  readonly nodeId: string;
  readonly chunkIds: readonly string[];
  readonly ordinal: number;
  readonly kind: string;
  readonly content: string;
  readonly startChar: number;
  readonly endChar: number;
  readonly totalChars: number;
  readonly truncated: boolean;
  readonly sourceLocation: Readonly<Record<string, unknown>>;
}

export interface KnowledgeVfsInspectResult {
  readonly path: string;
  readonly kind: KnowledgeVfsEntryKind;
  readonly metadata: Readonly<Record<string, unknown>>;
}

const UUID_PATTERN =
  "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}";
const documentPattern = new RegExp(`^/documents/(${UUID_PATTERN})$`);
const canonicalDirectoryPattern = new RegExp(
  `^/documents/(${UUID_PATTERN})/canonical$`,
);
const canonicalPattern = new RegExp(
  `^/documents/(${UUID_PATTERN})/canonical/(${UUID_PATTERN})$`,
);
const nodesPattern = new RegExp(
  `^/documents/(${UUID_PATTERN})/canonical/(${UUID_PATTERN})/nodes$`,
);
const nodePattern = new RegExp(
  `^/documents/(${UUID_PATTERN})/canonical/(${UUID_PATTERN})/nodes/(0|[1-9][0-9]*)$`,
);

type ParsedPath =
  | { kind: "root" }
  | { kind: "documents" }
  | { kind: "document"; documentId: string }
  | { kind: "canonical-directory"; documentId: string }
  | { kind: "canonical"; documentId: string; canonicalDocumentId: string }
  | { kind: "nodes"; documentId: string; canonicalDocumentId: string }
  | {
      kind: "node";
      documentId: string;
      canonicalDocumentId: string;
      ordinal: number;
    };

function parsePath(path: string): ParsedPath {
  if (path === "/") return { kind: "root" };
  if (path === "/documents") return { kind: "documents" };
  let match = documentPattern.exec(path);
  if (match?.[1]) return { kind: "document", documentId: match[1] };
  match = canonicalDirectoryPattern.exec(path);
  if (match?.[1]) return { kind: "canonical-directory", documentId: match[1] };
  match = canonicalPattern.exec(path);
  if (match?.[1] && match[2]) {
    return { kind: "canonical", documentId: match[1], canonicalDocumentId: match[2] };
  }
  match = nodesPattern.exec(path);
  if (match?.[1] && match[2]) {
    return { kind: "nodes", documentId: match[1], canonicalDocumentId: match[2] };
  }
  match = nodePattern.exec(path);
  if (match?.[1] && match[2] && match[3]) {
    return {
      kind: "node",
      documentId: match[1],
      canonicalDocumentId: match[2],
      ordinal: Number(match[3]),
    };
  }
  throw new KnowledgeVfsError("invalid_path", "Knowledge path is invalid.");
}

function boundedInteger(
  value: number | undefined,
  fallback: number,
  maximum: number,
  name: string,
): number {
  if (value === undefined) return fallback;
  if (!Number.isSafeInteger(value) || value < 1) {
    throw new KnowledgeVfsError("invalid_request", `${name} must be a positive integer.`);
  }
  return Math.min(value, maximum);
}

function boundedQuery(query: string): string {
  const value = query.trim();
  if (!value || value.length > 500) {
    throw new KnowledgeVfsError(
      "invalid_request",
      "Query must contain between 1 and 500 characters.",
    );
  }
  return value;
}

function canonicalPath(record: KnowledgeVfsCanonicalDocument): string {
  return `/documents/${record.documentId}/canonical/${record.canonicalDocumentId}`;
}

function nodePath(node: KnowledgeVfsNode): string {
  return `/documents/${node.documentId}/canonical/${node.canonicalDocumentId}/nodes/${node.ordinal}`;
}

function unavailable(): never {
  throw new KnowledgeVfsError("unavailable", "Knowledge path is unavailable.");
}

export class KnowledgeVfs {
  constructor(private readonly store: KnowledgeVfsStore) {}

  async list(
    scope: KnowledgeVfsScope,
    input: { readonly path?: string; readonly limit?: number },
  ): Promise<KnowledgeVfsListResult> {
    const path = input.path ?? "/";
    const parsed = parsePath(path);
    const limit = boundedInteger(input.limit, 20, 100, "limit");
    if (parsed.kind === "root") {
      return {
        path,
        entries: [{ path: "/documents", name: "documents", kind: "directory" }],
        truncated: false,
      };
    }
    if (parsed.kind === "documents") {
      const records = await this.store.listDocuments(scope, limit + 1);
      return {
        path,
        entries: records.slice(0, limit).map((record) => ({
          path: `/documents/${record.documentId}`,
          name: record.title,
          kind: "document",
        })),
        truncated: records.length > limit,
      };
    }
    if (parsed.kind === "document") {
      if (!(await this.store.getDocument(scope, parsed.documentId))) unavailable();
      return {
        path,
        entries: [{ path: `${path}/canonical`, name: "canonical", kind: "directory" }],
        truncated: false,
      };
    }
    if (parsed.kind === "canonical-directory") {
      if (!(await this.store.getDocument(scope, parsed.documentId))) unavailable();
      const records = await this.store.listCanonicalDocuments(
        scope,
        parsed.documentId,
        limit + 1,
      );
      return {
        path,
        entries: records.slice(0, limit).map((record) => ({
          path: canonicalPath(record),
          name: `${record.originalFilename} v${record.versionNumber}`,
          kind: "canonical",
        })),
        truncated: records.length > limit,
      };
    }
    if (parsed.kind === "canonical") {
      const record = await this.store.getCanonicalDocument(
        scope,
        parsed.documentId,
        parsed.canonicalDocumentId,
      );
      if (!record) unavailable();
      return {
        path,
        entries: [{ path: `${path}/nodes`, name: "nodes", kind: "directory" }],
        truncated: false,
      };
    }
    if (parsed.kind === "nodes") {
      if (
        !(await this.store.getCanonicalDocument(
          scope,
          parsed.documentId,
          parsed.canonicalDocumentId,
        ))
      ) {
        unavailable();
      }
      const nodes = await this.store.listNodes(
        scope,
        parsed.documentId,
        parsed.canonicalDocumentId,
        limit + 1,
      );
      return {
        path,
        entries: nodes.slice(0, limit).map((node) => ({
          path: nodePath(node),
          name: `${node.ordinal}-${node.kind}`,
          kind: "node",
        })),
        truncated: nodes.length > limit,
      };
    }
    throw new KnowledgeVfsError("invalid_path", "Knowledge path is not a directory.");
  }

  async find(
    scope: KnowledgeVfsScope,
    input: { readonly query: string; readonly limit?: number },
  ): Promise<KnowledgeVfsFindResult> {
    const query = boundedQuery(input.query);
    const limit = boundedInteger(input.limit, 20, 50, "limit");
    const records = await this.store.find(scope, query, limit + 1);
    return {
      entries: records.slice(0, limit).map((record) => ({
        path: canonicalPath(record),
        name: `${record.title} — ${record.originalFilename}`,
        kind: "canonical",
      })),
      truncated: records.length > limit,
    };
  }

  async grep(
    scope: KnowledgeVfsScope,
    input: { readonly query: string; readonly limit?: number; readonly snippetChars?: number },
  ): Promise<KnowledgeVfsGrepResult> {
    const query = boundedQuery(input.query);
    const limit = boundedInteger(input.limit, 20, 50, "limit");
    const snippetChars = boundedInteger(input.snippetChars, 320, 1_000, "snippetChars");
    const records = await this.store.grep(scope, query, limit + 1);
    const bounded = records.slice(0, limit);
    const nodeIds = bounded.map(({ node }) => node.nodeId);
    const chunkIdsByNode = new Map<string, string[]>();
    for (const link of await this.store.resolveChunkIds(scope, nodeIds)) {
      const bucket = chunkIdsByNode.get(link.nodeId) ?? [];
      if (!bucket.includes(link.chunkId)) bucket.push(link.chunkId);
      chunkIdsByNode.set(link.nodeId, bucket);
    }
    return {
      matches: bounded.map(({ node, matchOffset }) => {
        const start = Math.max(0, matchOffset - Math.floor(snippetChars / 3));
        return {
          path: nodePath(node),
          documentId: node.documentId,
          documentVersionId: node.documentVersionId,
          title: node.title,
          nodeId: node.nodeId,
          chunkIds: chunkIdsByNode.get(node.nodeId) ?? [],
          matchOffset,
          snippet: node.content.slice(start, start + snippetChars),
          sourceLocation: node.sourceLocation,
        };
      }),
      truncated: records.length > limit,
    };
  }

  async read(
    scope: KnowledgeVfsScope,
    input: { readonly path: string; readonly offset?: number; readonly maxChars?: number },
  ): Promise<KnowledgeVfsReadResult> {
    const parsed = parsePath(input.path);
    if (parsed.kind !== "node") {
      throw new KnowledgeVfsError("invalid_path", "Only canonical node paths are readable.");
    }
    const offset = input.offset ?? 0;
    if (!Number.isSafeInteger(offset) || offset < 0) {
      throw new KnowledgeVfsError("invalid_request", "offset must be a non-negative integer.");
    }
    const maxChars = boundedInteger(input.maxChars, 8_000, 32_000, "maxChars");
    const node = await this.store.getNode(
      scope,
      parsed.documentId,
      parsed.canonicalDocumentId,
      parsed.ordinal,
    );
    if (!node) unavailable();
    const links = await this.store.resolveChunkIds(scope, [node.nodeId]);
    const chunkIds = [...new Set(links.map((link) => link.chunkId))];
    const content = node.content.slice(offset, offset + maxChars);
    return {
      path: input.path,
      documentId: node.documentId,
      documentVersionId: node.documentVersionId,
      title: node.title,
      canonicalDocumentId: node.canonicalDocumentId,
      nodeId: node.nodeId,
      chunkIds,
      ordinal: node.ordinal,
      kind: node.kind,
      content,
      startChar: Math.min(offset, node.content.length),
      endChar: Math.min(offset + content.length, node.content.length),
      totalChars: node.content.length,
      truncated: offset + content.length < node.content.length,
      sourceLocation: node.sourceLocation,
    };
  }

  async inspect(
    scope: KnowledgeVfsScope,
    input: { readonly path: string },
  ): Promise<KnowledgeVfsInspectResult> {
    const parsed = parsePath(input.path);
    if (parsed.kind === "root" || parsed.kind === "documents") {
      return { path: input.path, kind: "directory", metadata: { writable: false } };
    }
    if (parsed.kind === "document" || parsed.kind === "canonical-directory") {
      const record = await this.store.getDocument(scope, parsed.documentId);
      if (!record) unavailable();
      return {
        path: input.path,
        kind: parsed.kind === "document" ? "document" : "directory",
        metadata: { documentId: record.documentId, title: record.title, writable: false },
      };
    }
    if (parsed.kind === "canonical" || parsed.kind === "nodes") {
      const record = await this.store.getCanonicalDocument(
        scope,
        parsed.documentId,
        parsed.canonicalDocumentId,
      );
      if (!record) unavailable();
      return {
        path: input.path,
        kind: parsed.kind === "canonical" ? "canonical" : "directory",
        metadata: {
          documentId: record.documentId,
          canonicalDocumentId: record.canonicalDocumentId,
          documentVersionId: record.documentVersionId,
          versionNumber: record.versionNumber,
          canonicalFormat: record.canonicalFormat,
          schemaVersion: record.schemaVersion,
          parserName: record.parserName,
          parserVersion: record.parserVersion,
          sourceFileId: record.sourceFileId,
          originalFilename: record.originalFilename,
          mediaType: record.mediaType,
          byteSize: record.byteSize,
          nodeCount: record.nodeCount,
          writable: false,
        },
      };
    }
    const node = await this.store.getNode(
      scope,
      parsed.documentId,
      parsed.canonicalDocumentId,
      parsed.ordinal,
    );
    if (!node) unavailable();
    return {
      path: input.path,
      kind: "node",
      metadata: {
        documentId: node.documentId,
        canonicalDocumentId: node.canonicalDocumentId,
        nodeId: node.nodeId,
        ordinal: node.ordinal,
        nodeKind: node.kind,
        charCount: node.content.length,
        sourceLocation: node.sourceLocation,
        writable: false,
      },
    };
  }
}
