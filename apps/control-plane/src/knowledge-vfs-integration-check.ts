import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";

import { Client } from "pg";

import { KnowledgeVfs, KnowledgeVfsError } from "./knowledge-vfs.js";
import { PostgresKnowledgeVfsStore } from "./knowledge-vfs-postgres.js";

function requiredEnvironment(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is required.`);
  return value;
}

async function main(): Promise<void> {
  const databaseUrl = requiredEnvironment("DATABASE_URL");
  const tenantId = randomUUID();
  const otherTenantId = randomUUID();
  const knowledgeBaseId = randomUUID();
  const otherKnowledgeBaseId = randomUUID();
  const documentId = randomUUID();
  const otherDocumentId = randomUUID();
  const versionId = randomUUID();
  const otherVersionId = randomUUID();
  const sourceFileId = randomUUID();
  const otherSourceFileId = randomUUID();
  const canonicalDocumentId = randomUUID();
  const otherCanonicalDocumentId = randomUUID();
  const firstNodeId = randomUUID();
  const secondNodeId = randomUUID();
  const client = new Client({ connectionString: databaseUrl });
  await client.connect();
  try {
    await client.query(
      `insert into knowledge_bases (id, tenant_id, slug, name)
       values ($1, $2, 'vfs-primary', 'VFS Primary'),
              ($3, $4, 'vfs-other', 'VFS Other')`,
      [knowledgeBaseId, tenantId, otherKnowledgeBaseId, otherTenantId],
    );
    await client.query(
      `insert into documents (id, knowledge_base_id, external_key, title)
       values ($1, $2, 'retention', 'Retention Policy'),
              ($3, $4, 'private', 'Other Tenant Private')`,
      [documentId, knowledgeBaseId, otherDocumentId, otherKnowledgeBaseId],
    );
    await client.query(
      `insert into document_versions
         (id, document_id, version_number, source_checksum_sha256, status)
       values ($1, $2, 1, $3, 'ready'), ($4, $5, 1, $6, 'ready')`,
      [versionId, documentId, "1".repeat(64), otherVersionId, otherDocumentId, "2".repeat(64)],
    );
    await client.query(
      `insert into source_files
         (id, document_version_id, object_key, media_type, byte_size,
          checksum_sha256, original_filename)
       values ($1, $2, $3, 'text/markdown', 128, $4, 'retention.md'),
              ($5, $6, $7, 'text/plain', 64, $8, 'private.txt')`,
      [
        sourceFileId,
        versionId,
        `tenants/${tenantId}/retention.md`,
        "1".repeat(64),
        otherSourceFileId,
        otherVersionId,
        `tenants/${otherTenantId}/private.txt`,
        "2".repeat(64),
      ],
    );
    await client.query(
      `insert into canonical_documents
         (id, document_version_id, canonical_format, schema_version, parser_name, parser_version)
       values ($1, $2, 'pi-canonical-json', '1', 'text-markdown', '1'),
              ($3, $4, 'pi-canonical-json', '1', 'plain-text', '1')`,
      [canonicalDocumentId, versionId, otherCanonicalDocumentId, otherVersionId],
    );
    await client.query(
      `insert into document_nodes
         (id, canonical_document_id, ordinal, kind, content, source_location)
       values ($1, $2, 0, 'heading', 'Retention policy', '{"section":"Retention"}'::jsonb),
              ($3, $2, 1, 'paragraph',
               'Canonical records are retained for seven years after closure.',
               '{"section":"Retention","line_start":2,"line_end":2}'::jsonb),
              ($4, $5, 0, 'paragraph', 'Other tenant secret body', '{}'::jsonb)`,
      [firstNodeId, canonicalDocumentId, secondNodeId, randomUUID(), otherCanonicalDocumentId],
    );
  } finally {
    await client.end();
  }

  const store = new PostgresKnowledgeVfsStore(databaseUrl);
  const vfs = new KnowledgeVfs(store);
  const scope = { tenantId, knowledgeBaseId };
  const canonicalPath = `/documents/${documentId}/canonical/${canonicalDocumentId}`;
  const nodePath = `${canonicalPath}/nodes/1`;
  try {
    const documents = await vfs.list(scope, { path: "/documents" });
    assert.deepEqual(documents.entries.map(({ name }) => name), ["Retention Policy"]);

    const nodes = await vfs.list(scope, { path: `${canonicalPath}/nodes`, limit: 1 });
    assert.equal(nodes.entries.length, 1);
    assert.equal(nodes.truncated, true);

    const found = await vfs.find(scope, { query: "retention.md" });
    assert.equal(found.entries[0]?.path, canonicalPath);
    const grep = await vfs.grep(scope, { query: "seven years" });
    assert.equal(grep.matches[0]?.path, nodePath);
    assert.doesNotMatch(JSON.stringify(grep), /Other tenant secret body/);

    const read = await vfs.read(scope, { path: nodePath, maxChars: 20 });
    assert.equal(read.content, "Canonical records ar");
    assert.equal(read.nodeId, secondNodeId);
    assert.equal(read.truncated, true);
    assert.deepEqual(read.sourceLocation, {
      section: "Retention",
      line_end: 2,
      line_start: 2,
    });

    const inspected = await vfs.inspect(scope, { path: canonicalPath });
    const metadata = JSON.stringify(inspected);
    assert.match(metadata, /retention\.md/);
    assert.doesNotMatch(metadata, /tenants\//);

    for (const deniedScope of [
      { tenantId: otherTenantId, knowledgeBaseId },
      { tenantId, knowledgeBaseId: otherKnowledgeBaseId },
    ]) {
      await assert.rejects(
        vfs.read(deniedScope, { path: nodePath }),
        (error: unknown) =>
          error instanceof KnowledgeVfsError && error.code === "unavailable",
      );
    }
    const otherTenantDocuments = await vfs.list(
      { tenantId: otherTenantId, knowledgeBaseId },
      { path: "/documents" },
    );
    assert.deepEqual(otherTenantDocuments.entries, []);
  } finally {
    await store.close();
  }
  console.log("Knowledge VFS integration check passed.");
}

await main();
