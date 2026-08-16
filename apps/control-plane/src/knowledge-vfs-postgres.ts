import { Pool, type QueryResultRow } from "pg";

import type {
  KnowledgeVfsCanonicalDocument,
  KnowledgeVfsDocument,
  KnowledgeVfsGrepMatch,
  KnowledgeVfsNode,
  KnowledgeVfsScope,
  KnowledgeVfsStore,
} from "./knowledge-vfs.js";

interface DocumentRow extends QueryResultRow {
  document_id: string;
  title: string;
}

interface CanonicalRow extends QueryResultRow {
  document_id: string;
  title: string;
  canonical_document_id: string;
  document_version_id: string;
  version_number: number;
  canonical_format: string;
  schema_version: string;
  parser_name: string;
  parser_version: string;
  source_file_id: string;
  original_filename: string;
  media_type: string;
  byte_size: string;
  node_count: string;
}

interface NodeRow extends QueryResultRow {
  document_id: string;
  document_version_id: string;
  title: string;
  canonical_document_id: string;
  node_id: string;
  ordinal: number;
  kind: string;
  content: string;
  source_location: Record<string, unknown>;
  match_offset?: number;
}

function mapDocument(row: DocumentRow): KnowledgeVfsDocument {
  return { documentId: row.document_id, title: row.title };
}

function mapCanonical(row: CanonicalRow): KnowledgeVfsCanonicalDocument {
  return {
    documentId: row.document_id,
    title: row.title,
    canonicalDocumentId: row.canonical_document_id,
    documentVersionId: row.document_version_id,
    versionNumber: row.version_number,
    canonicalFormat: row.canonical_format,
    schemaVersion: row.schema_version,
    parserName: row.parser_name,
    parserVersion: row.parser_version,
    sourceFileId: row.source_file_id,
    originalFilename: row.original_filename,
    mediaType: row.media_type,
    byteSize: Number(row.byte_size),
    nodeCount: Number(row.node_count),
  };
}

function mapNode(row: NodeRow): KnowledgeVfsNode {
  return {
    documentId: row.document_id,
    documentVersionId: row.document_version_id,
    title: row.title,
    canonicalDocumentId: row.canonical_document_id,
    nodeId: row.node_id,
    ordinal: row.ordinal,
    kind: row.kind,
    content: row.content,
    sourceLocation: row.source_location,
  };
}

const canonicalSelect = `
  select d.id as document_id, d.title, c.id as canonical_document_id,
         v.id as document_version_id, v.version_number, c.canonical_format,
         c.schema_version, c.parser_name, c.parser_version,
         s.id as source_file_id, s.original_filename, s.media_type, s.byte_size,
         count(n.id)::bigint as node_count
  from canonical_documents c
  join document_versions v on v.id = c.document_version_id
  join documents d on d.id = v.document_id
  join knowledge_bases k on k.id = d.knowledge_base_id
  join source_files s on s.document_version_id = v.id
  left join document_nodes n on n.canonical_document_id = c.id
`;

const canonicalGroup = `
  group by d.id, d.title, c.id, v.id, v.version_number, c.canonical_format,
           c.schema_version, c.parser_name, c.parser_version,
           s.id, s.original_filename, s.media_type, s.byte_size
`;

const nodeSelect = `
  select d.id as document_id, v.id as document_version_id, d.title,
         c.id as canonical_document_id, n.id as node_id,
         n.ordinal, n.kind, n.content, n.source_location
  from document_nodes n
  join canonical_documents c on c.id = n.canonical_document_id
  join document_versions v on v.id = c.document_version_id
  join documents d on d.id = v.document_id
  join knowledge_bases k on k.id = d.knowledge_base_id
`;

export class PostgresKnowledgeVfsStore implements KnowledgeVfsStore {
  readonly #pool: Pool;

  constructor(databaseUrl: string) {
    this.#pool = new Pool({
      connectionString: databaseUrl,
      connectionTimeoutMillis: 2_000,
      query_timeout: 5_000,
      statement_timeout: 5_000,
      max: 5,
    });
  }

  close(): Promise<void> {
    return this.#pool.end();
  }

  async listDocuments(
    scope: KnowledgeVfsScope,
    limit: number,
  ): Promise<readonly KnowledgeVfsDocument[]> {
    const result = await this.#pool.query<DocumentRow>(
      `
      select distinct d.id as document_id, d.title
      from documents d
      join knowledge_bases k on k.id = d.knowledge_base_id
      join document_versions v on v.document_id = d.id and v.status = 'ready'
      join canonical_documents c on c.document_version_id = v.id
      where k.id = $1 and k.tenant_id = $2
      order by d.title, d.id
      limit $3
      `,
      [scope.knowledgeBaseId, scope.tenantId, limit],
    );
    return result.rows.map(mapDocument);
  }

  async getDocument(
    scope: KnowledgeVfsScope,
    documentId: string,
  ): Promise<KnowledgeVfsDocument | undefined> {
    const result = await this.#pool.query<DocumentRow>(
      `
      select d.id as document_id, d.title
      from documents d
      join knowledge_bases k on k.id = d.knowledge_base_id
      where d.id = $3 and k.id = $1 and k.tenant_id = $2
        and exists (
          select 1 from document_versions v
          join canonical_documents c on c.document_version_id = v.id
          where v.document_id = d.id and v.status = 'ready'
        )
      `,
      [scope.knowledgeBaseId, scope.tenantId, documentId],
    );
    return result.rows[0] ? mapDocument(result.rows[0]) : undefined;
  }

  async listCanonicalDocuments(
    scope: KnowledgeVfsScope,
    documentId: string,
    limit: number,
  ): Promise<readonly KnowledgeVfsCanonicalDocument[]> {
    const result = await this.#pool.query<CanonicalRow>(
      `${canonicalSelect}
       where k.id = $1 and k.tenant_id = $2 and d.id = $3 and v.status = 'ready'
       ${canonicalGroup}
       order by v.version_number desc, c.id
       limit $4`,
      [scope.knowledgeBaseId, scope.tenantId, documentId, limit],
    );
    return result.rows.map(mapCanonical);
  }

  async getCanonicalDocument(
    scope: KnowledgeVfsScope,
    documentId: string,
    canonicalDocumentId: string,
  ): Promise<KnowledgeVfsCanonicalDocument | undefined> {
    const result = await this.#pool.query<CanonicalRow>(
      `${canonicalSelect}
       where k.id = $1 and k.tenant_id = $2 and d.id = $3 and c.id = $4
         and v.status = 'ready'
       ${canonicalGroup}`,
      [scope.knowledgeBaseId, scope.tenantId, documentId, canonicalDocumentId],
    );
    return result.rows[0] ? mapCanonical(result.rows[0]) : undefined;
  }

  async listNodes(
    scope: KnowledgeVfsScope,
    documentId: string,
    canonicalDocumentId: string,
    limit: number,
  ): Promise<readonly KnowledgeVfsNode[]> {
    const result = await this.#pool.query<NodeRow>(
      `${nodeSelect}
       where k.id = $1 and k.tenant_id = $2 and d.id = $3 and c.id = $4
         and v.status = 'ready'
       order by n.ordinal
       limit $5`,
      [scope.knowledgeBaseId, scope.tenantId, documentId, canonicalDocumentId, limit],
    );
    return result.rows.map(mapNode);
  }

  async getNode(
    scope: KnowledgeVfsScope,
    documentId: string,
    canonicalDocumentId: string,
    ordinal: number,
  ): Promise<KnowledgeVfsNode | undefined> {
    const result = await this.#pool.query<NodeRow>(
      `${nodeSelect}
       where k.id = $1 and k.tenant_id = $2 and d.id = $3 and c.id = $4
         and n.ordinal = $5 and v.status = 'ready'`,
      [scope.knowledgeBaseId, scope.tenantId, documentId, canonicalDocumentId, ordinal],
    );
    return result.rows[0] ? mapNode(result.rows[0]) : undefined;
  }

  async find(
    scope: KnowledgeVfsScope,
    query: string,
    limit: number,
  ): Promise<readonly KnowledgeVfsCanonicalDocument[]> {
    const result = await this.#pool.query<CanonicalRow>(
      `${canonicalSelect}
       where k.id = $1 and k.tenant_id = $2 and v.status = 'ready'
         and (position(lower($3) in lower(d.title)) > 0
              or position(lower($3) in lower(s.original_filename)) > 0)
       ${canonicalGroup}
       order by d.title, v.version_number desc, c.id
       limit $4`,
      [scope.knowledgeBaseId, scope.tenantId, query, limit],
    );
    return result.rows.map(mapCanonical);
  }

  async grep(
    scope: KnowledgeVfsScope,
    query: string,
    limit: number,
  ): Promise<readonly KnowledgeVfsGrepMatch[]> {
    const result = await this.#pool.query<NodeRow>(
      `${nodeSelect.replace(
        "n.source_location",
        "n.source_location, position(lower($3) in lower(n.content)) - 1 as match_offset",
      )}
       where k.id = $1 and k.tenant_id = $2 and v.status = 'ready'
         and position(lower($3) in lower(n.content)) > 0
       order by d.id, c.id, n.ordinal
       limit $4`,
      [scope.knowledgeBaseId, scope.tenantId, query, limit],
    );
    return result.rows.map((row) => ({
      node: mapNode(row),
      matchOffset: row.match_offset ?? 0,
    }));
  }

  async resolveChunkIds(
    scope: KnowledgeVfsScope,
    nodeIds: readonly string[],
  ): Promise<readonly { nodeId: string; chunkId: string }[]> {
    if (nodeIds.length === 0) return [];
    const result = await this.#pool.query<{
      node_id: string;
      chunk_id: string;
    }>(
      `
      select distinct cs.document_node_id as node_id, ch.id as chunk_id
      from chunk_spans cs
      join chunks ch on ch.id = cs.chunk_id
      join chunk_projections p on p.id = ch.chunk_projection_id and p.status = 'ready'
      join canonical_documents c on c.id = p.canonical_document_id
      join document_versions v on v.id = c.document_version_id and v.status = 'ready'
      join documents d on d.id = v.document_id
      join knowledge_bases k on k.id = d.knowledge_base_id
      where k.id = $1 and k.tenant_id = $2
        and cs.document_node_id = any($3::uuid[])
      order by cs.document_node_id, ch.id
      `,
      [scope.knowledgeBaseId, scope.tenantId, nodeIds],
    );
    return result.rows.map((row) => ({
      nodeId: row.node_id,
      chunkId: row.chunk_id,
    }));
  }
}
