import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";

import { Client } from "pg";

import { buildControlPlane } from "./app.js";
import { StaticBearerAuthenticator } from "./auth.js";
import { PostgresKnowledgeBaseRepository } from "./knowledge-bases-postgres.js";
import { KnowledgeBaseService } from "./knowledge-bases.js";

function requiredEnvironment(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is required.`);
  return value;
}

const databaseUrl = requiredEnvironment("DATABASE_URL");
const token = requiredEnvironment("CONTROL_PLANE_API_TOKEN");
const tenantId = requiredEnvironment("CONTROL_PLANE_TENANT_ID");
const otherTenantId = randomUUID();
const client = new Client({ connectionString: databaseUrl });
await client.connect();
try {
  await client.query(
    `insert into knowledge_bases (id, tenant_id, slug, name)
     values ($1, $2, 'private', 'Other Tenant Private')`,
    [randomUUID(), otherTenantId],
  );
} finally {
  await client.end();
}

const repository = new PostgresKnowledgeBaseRepository(databaseUrl);
const app = buildControlPlane({
  authenticator: new StaticBearerAuthenticator(token, tenantId),
  knowledgeBases: new KnowledgeBaseService(repository),
});
try {
  const headers = { authorization: `Bearer ${token}` };
  const created = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases",
    headers,
    payload: { slug: "policies", name: "Policies" },
  });
  const retry = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases",
    headers,
    payload: { slug: "policies", name: "Policies" },
  });
  const conflict = await app.inject({
    method: "POST",
    url: "/v1/knowledge-bases",
    headers,
    payload: { slug: "policies", name: "Different Name" },
  });
  const listed = await app.inject({ method: "GET", url: "/v1/knowledge-bases", headers });
  const denied = await app.inject({
    method: "GET",
    url: "/v1/knowledge-bases",
    headers: { authorization: "Bearer wrong" },
  });

  assert.equal(created.statusCode, 201);
  assert.equal(retry.statusCode, 200);
  assert.equal(retry.json().id, created.json().id);
  assert.equal(conflict.statusCode, 409);
  assert.equal(denied.statusCode, 401);
  assert.deepEqual(listed.json().items.map(({ name }: { name: string }) => name), ["Policies"]);
  assert.doesNotMatch(listed.body, /Other Tenant Private/);
} finally {
  await app.close();
  await repository.close();
}
console.log("Authenticated knowledge API integration check passed.");
