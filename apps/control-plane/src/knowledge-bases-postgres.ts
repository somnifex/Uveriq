import { randomUUID } from "node:crypto";

import type { CreateKnowledgeBaseRequest, KnowledgeBaseItem } from "@pi-rag/contracts";
import { Pool, type QueryResultRow } from "pg";

import {
  KnowledgeBaseConflictError,
  type KnowledgeBaseRepository,
} from "./knowledge-bases.js";

interface KnowledgeBaseRow extends QueryResultRow {
  id: string;
  slug: string;
  name: string;
  created_at: Date;
}

function mapRow(row: KnowledgeBaseRow): KnowledgeBaseItem {
  return {
    id: row.id,
    slug: row.slug,
    name: row.name,
    created_at: row.created_at.toISOString(),
  };
}

export class PostgresKnowledgeBaseRepository implements KnowledgeBaseRepository {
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

  async list(tenantId: string): Promise<readonly KnowledgeBaseItem[]> {
    const result = await this.#pool.query<KnowledgeBaseRow>(
      `select id, slug, name, created_at
       from knowledge_bases where tenant_id = $1 order by name, id`,
      [tenantId],
    );
    return result.rows.map(mapRow);
  }

  async create(
    tenantId: string,
    input: CreateKnowledgeBaseRequest,
  ): Promise<{ readonly item: KnowledgeBaseItem; readonly created: boolean }> {
    const client = await this.#pool.connect();
    try {
      await client.query("begin");
      const inserted = await client.query<KnowledgeBaseRow>(
        `insert into knowledge_bases (id, tenant_id, slug, name)
         values ($1, $2, $3, $4)
         on conflict (tenant_id, slug) do nothing
         returning id, slug, name, created_at`,
        [randomUUID(), tenantId, input.slug, input.name],
      );
      const row = inserted.rows[0];
      if (row) {
        await client.query("commit");
        return { item: mapRow(row), created: true };
      }
      const existing = await client.query<KnowledgeBaseRow>(
        `select id, slug, name, created_at
         from knowledge_bases where tenant_id = $1 and slug = $2`,
        [tenantId, input.slug],
      );
      const existingRow = existing.rows[0];
      if (!existingRow || existingRow.name !== input.name) {
        throw new KnowledgeBaseConflictError("Slug is already used by another knowledge base.");
      }
      await client.query("commit");
      return { item: mapRow(existingRow), created: false };
    } catch (error) {
      await client.query("rollback");
      throw error;
    } finally {
      client.release();
    }
  }
}
