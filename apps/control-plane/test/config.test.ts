import assert from "node:assert/strict";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import test from "node:test";

import { ConfigurationError, loadConfig } from "../src/config.js";

const validEnvironment = {
  DATABASE_URL: "postgresql://app:synthetic@localhost:5432/pi_rag",
  OPENSEARCH_URL: "http://localhost:9200",
  OBJECT_STORAGE_ENDPOINT: "http://localhost:9000",
  OBJECT_STORAGE_ACCESS_KEY: "synthetic-access",
  OBJECT_STORAGE_SECRET_KEY: "synthetic-secret",
  OBJECT_STORAGE_BUCKET: "documents",
  EMBEDDING_BASE_URL: "https://models.example.test/embedding",
  EMBEDDING_API_KEY: "synthetic-embedding-key",
  EMBEDDING_MODEL: "embedding-test",
  RERANK_BASE_URL: "https://models.example.test/rerank",
  RERANK_API_KEY: "synthetic-rerank-key",
  RERANK_MODEL: "rerank-test",
  LLM_BASE_URL: "https://models.example.test/llm",
  LLM_API_KEY: "synthetic-llm-key",
  LLM_MODEL: "llm-test",
};

test("loads typed configuration from synthetic values", () => {
  const config = loadConfig({ environment: validEnvironment, envFile: false });

  assert.equal(config.opensearchUrl.hostname, "localhost");
  assert.equal(config.embedding.model, "embedding-test");
  assert.equal(config.embedding.apiKey.reveal(), "synthetic-embedding-key");
  assert.equal(JSON.stringify(config.embedding.apiKey), '"[REDACTED]"');
  const serialized = JSON.stringify(config);
  assert.doesNotMatch(serialized, /synthetic|app:synthetic/);
});

test("reports missing fields without exposing configuration values", () => {
  const sentinel = "must-never-appear-in-errors";
  assert.throws(
    () =>
      loadConfig({
        environment: { ...validEnvironment, DATABASE_URL: "", EMBEDDING_API_KEY: sentinel },
        envFile: false,
      }),
    (error: unknown) => {
      assert.ok(error instanceof ConfigurationError);
      assert.match(error.message, /DATABASE_URL is required/);
      assert.doesNotMatch(error.message, new RegExp(sentinel));
      return true;
    },
  );
});

test("disables vision when its endpoint or key is missing", () => {
  const config = loadConfig({
    environment: { ...validEnvironment, VISION_MODEL: "vision-test" },
    envFile: false,
  });

  assert.equal(config.vision, undefined);
});

test("requires a vision model when the capability is configured", () => {
  assert.throws(
    () =>
      loadConfig({
        environment: {
          ...validEnvironment,
          VISION_BASE_URL: "https://models.example.test/vision",
          VISION_API_KEY: "synthetic-vision-key",
        },
        envFile: false,
      }),
    /VISION_MODEL is required/,
  );
});

test("loads optional workspace authentication without serializing its key", () => {
  const config = loadConfig({
    environment: {
      ...validEnvironment,
      CONTROL_PLANE_API_TOKEN: "synthetic-workspace-key",
      CONTROL_PLANE_TENANT_ID: "10000000-0000-4000-8000-000000000001",
    },
    envFile: false,
  });

  assert.equal(config.auth?.tenantId, "10000000-0000-4000-8000-000000000001");
  assert.equal(config.auth?.token.reveal(), "synthetic-workspace-key");
  assert.doesNotMatch(JSON.stringify(config), /synthetic-workspace-key/);
});

test("requires workspace key and tenant identity together", () => {
  assert.throws(
    () =>
      loadConfig({
        environment: { ...validEnvironment, CONTROL_PLANE_API_TOKEN: "key-only" },
        envFile: false,
      }),
    /CONTROL_PLANE_TENANT_ID is required/,
  );
});

test("loads an explicit env file without reading the repository secret file", async () => {
  const testRoot = path.resolve(".runtime/test");
  await mkdir(testRoot, { recursive: true });
  const fixtureRoot = await mkdtemp(path.join(testRoot, "config-"));
  const envFile = path.join(fixtureRoot, "synthetic.env");

  try {
    await writeFile(
      envFile,
      Object.entries(validEnvironment)
        .map(([name, value]) => `${name}=${value}`)
        .join("\n"),
      "utf8",
    );
    const config = loadConfig({ environment: {}, envFile });
    assert.equal(config.objectStorage.bucket, "documents");
  } finally {
    await rm(fixtureRoot, { recursive: true });
  }
});
