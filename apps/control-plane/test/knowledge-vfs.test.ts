import assert from "node:assert/strict";
import test from "node:test";

import {
  KnowledgeVfs,
  KnowledgeVfsError,
  type KnowledgeVfsCanonicalDocument,
  type KnowledgeVfsNode,
  type KnowledgeVfsScope,
  type KnowledgeVfsStore,
} from "../src/knowledge-vfs.js";
import { createKnowledgeVfsPiTools } from "../src/knowledge-vfs-pi.js";

const scope: KnowledgeVfsScope = {
  tenantId: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  knowledgeBaseId: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
};
const documentId = "11111111-1111-4111-8111-111111111111";
const canonicalDocumentId = "22222222-2222-4222-8222-222222222222";
const nodePath = `/documents/${documentId}/canonical/${canonicalDocumentId}/nodes/0`;

const canonical: KnowledgeVfsCanonicalDocument = {
  documentId,
  title: "Retention Policy",
  canonicalDocumentId,
  documentVersionId: "33333333-3333-4333-8333-333333333333",
  versionNumber: 2,
  canonicalFormat: "pi-canonical-json",
  schemaVersion: "1",
  parserName: "text-markdown",
  parserVersion: "1",
  sourceFileId: "44444444-4444-4444-8444-444444444444",
  originalFilename: "retention.md",
  mediaType: "text/markdown",
  byteSize: 120,
  nodeCount: 1,
};
const node: KnowledgeVfsNode = {
  documentId,
  documentVersionId: canonical.documentVersionId,
  title: canonical.title,
  canonicalDocumentId,
  nodeId: "55555555-5555-4555-8555-555555555555",
  ordinal: 0,
  kind: "paragraph",
  content: "Records are retained for seven years after closure.",
  sourceLocation: { section: "Retention", line_start: 4, line_end: 4 },
};

function fakeStore(scopes: KnowledgeVfsScope[]): KnowledgeVfsStore {
  const authorize = (candidate: KnowledgeVfsScope) => {
    scopes.push(candidate);
    assert.deepEqual(candidate, scope);
  };
  return {
    listDocuments: async (candidate) => {
      authorize(candidate);
      return [{ documentId, title: canonical.title }];
    },
    getDocument: async (candidate, requestedDocumentId) => {
      authorize(candidate);
      return requestedDocumentId === documentId
        ? { documentId, title: canonical.title }
        : undefined;
    },
    listCanonicalDocuments: async (candidate, requestedDocumentId) => {
      authorize(candidate);
      return requestedDocumentId === documentId ? [canonical] : [];
    },
    getCanonicalDocument: async (
      candidate,
      requestedDocumentId,
      requestedCanonicalId,
    ) => {
      authorize(candidate);
      return requestedDocumentId === documentId &&
        requestedCanonicalId === canonicalDocumentId
        ? canonical
        : undefined;
    },
    listNodes: async (candidate, requestedDocumentId, requestedCanonicalId) => {
      authorize(candidate);
      return requestedDocumentId === documentId &&
        requestedCanonicalId === canonicalDocumentId
        ? [node]
        : [];
    },
    getNode: async (
      candidate,
      requestedDocumentId,
      requestedCanonicalId,
      ordinal,
    ) => {
      authorize(candidate);
      return requestedDocumentId === documentId &&
        requestedCanonicalId === canonicalDocumentId &&
        ordinal === 0
        ? node
        : undefined;
    },
    find: async (candidate) => {
      authorize(candidate);
      return [canonical];
    },
    grep: async (candidate) => {
      authorize(candidate);
      return [{ node, matchOffset: 25 }];
    },
    resolveChunkIds: async (candidate) => {
      authorize(candidate);
      return [{ nodeId: node.nodeId, chunkId: "66666666-6666-4666-8666-666666666666" }];
    },
  };
}

test("logical list, find, and grep expose bounded canonical paths", async () => {
  const scopes: KnowledgeVfsScope[] = [];
  const vfs = new KnowledgeVfs(fakeStore(scopes));

  assert.deepEqual(await vfs.list(scope, {}), {
    path: "/",
    entries: [{ path: "/documents", name: "documents", kind: "directory" }],
    truncated: false,
  });
  const documents = await vfs.list(scope, { path: "/documents" });
  assert.equal(documents.entries[0]?.path, `/documents/${documentId}`);
  const canonicals = await vfs.list(scope, {
    path: `/documents/${documentId}/canonical`,
  });
  assert.equal(canonicals.entries[0]?.path, canonicalPath());
  const nodes = await vfs.list(scope, { path: `${canonicalPath()}/nodes` });
  assert.equal(nodes.entries[0]?.path, nodePath);

  const found = await vfs.find(scope, { query: "retention", limit: 500 });
  assert.equal(found.entries[0]?.kind, "canonical");
  const matches = await vfs.grep(scope, {
    query: "seven years",
    snippetChars: 20,
  });
  assert.equal(matches.matches[0]?.path, nodePath);
  assert.ok((matches.matches[0]?.snippet.length ?? 0) <= 20);
  assert.ok(scopes.length > 0);
});

test("read returns only a bounded canonical node slice with provenance", async () => {
  const vfs = new KnowledgeVfs(fakeStore([]));

  const result = await vfs.read(scope, { path: nodePath, offset: 8, maxChars: 12 });

  assert.equal(result.content, node.content.slice(8, 20));
  assert.equal(result.nodeId, node.nodeId);
  assert.equal(result.canonicalDocumentId, canonicalDocumentId);
  assert.deepEqual(result.sourceLocation, node.sourceLocation);
  assert.equal(result.truncated, true);
});

test("inspect returns metadata without canonical body or storage location", async () => {
  const vfs = new KnowledgeVfs(fakeStore([]));

  const canonicalMetadata = await vfs.inspect(scope, { path: canonicalPath() });
  const nodeMetadata = await vfs.inspect(scope, { path: nodePath });
  const serialized = JSON.stringify([canonicalMetadata, nodeMetadata]);

  assert.equal(canonicalMetadata.metadata.originalFilename, "retention.md");
  assert.equal(nodeMetadata.metadata.charCount, node.content.length);
  assert.doesNotMatch(serialized, /Records are retained/);
  assert.doesNotMatch(serialized, /object_key|api.?key|credential/i);
});

test("host paths and traversal never reach the canonical store", async () => {
  let calls = 0;
  const store = fakeStore([]);
  const guardedStore = new Proxy(store, {
    get(target, property, receiver) {
      const value = Reflect.get(target, property, receiver) as unknown;
      if (typeof value !== "function") return value;
      return (...arguments_: unknown[]) => {
        calls += 1;
        return Reflect.apply(value, target, arguments_);
      };
    },
  });
  const vfs = new KnowledgeVfs(guardedStore);

  for (const path of ["C:\\Windows\\system.ini", "/../../etc/passwd", "file:///etc/passwd"]) {
    await assert.rejects(
      vfs.read(scope, { path }),
      (error: unknown) => error instanceof KnowledgeVfsError && error.code === "invalid_path",
    );
  }
  assert.equal(calls, 0);
});

test("Pi adapter keeps tenant and knowledge-base scope outside model arguments", async () => {
  const scopes: KnowledgeVfsScope[] = [];
  const tools = createKnowledgeVfsPiTools(new KnowledgeVfs(fakeStore(scopes)));

  const payload = await tools.read(
    {
      path: nodePath,
      tenantId: "attacker-tenant",
      knowledgeBaseId: "attacker-kb",
      max_chars: 10,
    },
    scope,
    AbortSignal.timeout(1_000),
  );

  assert.equal(payload.resultCount, 1);
  assert.deepEqual(scopes, [scope, scope]);
  assert.equal((payload.data as { content: string }).content, node.content.slice(0, 10));
  assert.deepEqual(payload.candidates?.[0]?.chunk_ids, [
    "66666666-6666-4666-8666-666666666666",
  ]);
});

function canonicalPath(): string {
  return `/documents/${documentId}/canonical/${canonicalDocumentId}`;
}
