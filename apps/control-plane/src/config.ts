import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

import { parse } from "dotenv";
import { z } from "zod";

const requiredText = z.string().trim().min(1);
const requiredUrl = z.url();
const environmentSchema = z.object({
  DATABASE_URL: requiredText,
  OPENSEARCH_URL: requiredUrl,
  OBJECT_STORAGE_ENDPOINT: requiredUrl,
  OBJECT_STORAGE_ACCESS_KEY: requiredText,
  OBJECT_STORAGE_SECRET_KEY: requiredText,
  OBJECT_STORAGE_BUCKET: requiredText,
  EMBEDDING_BASE_URL: requiredUrl,
  EMBEDDING_API_KEY: requiredText,
  EMBEDDING_MODEL: requiredText,
  RERANK_BASE_URL: requiredUrl,
  RERANK_API_KEY: requiredText,
  RERANK_MODEL: requiredText,
  LLM_BASE_URL: requiredUrl,
  LLM_API_KEY: requiredText,
  LLM_MODEL: requiredText,
  CONTROL_PLANE_API_TOKEN: z.string().trim().optional(),
  CONTROL_PLANE_TENANT_ID: z.string().trim().optional(),
  INTERNAL_DELIVERY_URL: z.string().trim().optional(),
  INTERNAL_SERVICE_TOKEN: z.string().trim().optional(),
  VISION_BASE_URL: z.string().trim().optional(),
  VISION_API_KEY: z.string().trim().optional(),
  VISION_MODEL: z.string().trim().optional(),
});

export class SecretValue {
  readonly #value: string;

  constructor(value: string) {
    this.#value = value;
  }

  reveal(): string {
    return this.#value;
  }

  toJSON(): string {
    return "[REDACTED]";
  }

  toString(): string {
    return "[REDACTED]";
  }
}

export interface ProviderConfig {
  readonly baseUrl: URL;
  readonly apiKey: SecretValue;
  readonly model: string;
}

export interface AppConfig {
  readonly databaseUrl: SecretValue;
  readonly opensearchUrl: URL;
  readonly objectStorage: {
    readonly endpoint: URL;
    readonly accessKey: SecretValue;
    readonly secretKey: SecretValue;
    readonly bucket: string;
  };
  readonly embedding: ProviderConfig;
  readonly rerank: ProviderConfig;
  readonly llm: ProviderConfig;
  readonly vision: ProviderConfig | undefined;
  readonly auth: {
    readonly token: SecretValue;
    readonly tenantId: string;
  } | undefined;
  readonly delivery: {
    readonly baseUrl: URL;
    readonly token: SecretValue;
  } | undefined;
}

export interface ConfigurationIssue {
  readonly field: string;
  readonly message: string;
}

export class ConfigurationError extends Error {
  readonly issues: readonly ConfigurationIssue[];

  constructor(issues: readonly ConfigurationIssue[]) {
    super(`Invalid configuration: ${issues.map(({ field, message }) => `${field} ${message}`).join("; ")}`);
    this.name = "ConfigurationError";
    this.issues = issues;
  }
}

export interface LoadConfigOptions {
  readonly environment?: NodeJS.ProcessEnv;
  readonly envFile?: string | false;
}

function readEnvironmentFile(envFile: string | false): NodeJS.ProcessEnv {
  if (envFile === false || !existsSync(envFile)) {
    return {};
  }
  return parse(readFileSync(envFile));
}

function stableIssue(field: string, code: string): ConfigurationIssue {
  return {
    field,
    message: code === "invalid_format" ? "must be a valid URL" : "is required",
  };
}

function provider(baseUrl: string, apiKey: string, model: string): ProviderConfig {
  return Object.freeze({ baseUrl: new URL(baseUrl), apiKey: new SecretValue(apiKey), model });
}

export function loadConfig(options: LoadConfigOptions = {}): AppConfig {
  const envFile = options.envFile ?? path.resolve(".env");
  const environment = {
    ...readEnvironmentFile(envFile),
    ...(options.environment ?? process.env),
  };
  const parsed = environmentSchema.safeParse(environment);

  if (!parsed.success) {
    const issues = parsed.error.issues.map((issue) => stableIssue(String(issue.path[0]), issue.code));
    throw new ConfigurationError(issues);
  }

  const values = parsed.data;
  const visionEnabled = Boolean(values.VISION_BASE_URL && values.VISION_API_KEY);
  if (visionEnabled && !values.VISION_MODEL) {
    throw new ConfigurationError([{ field: "VISION_MODEL", message: "is required" }]);
  }
  const authEnabled = Boolean(values.CONTROL_PLANE_API_TOKEN || values.CONTROL_PLANE_TENANT_ID);
  if (authEnabled && (!values.CONTROL_PLANE_API_TOKEN || !values.CONTROL_PLANE_TENANT_ID)) {
    throw new ConfigurationError([
      {
        field: values.CONTROL_PLANE_API_TOKEN
          ? "CONTROL_PLANE_TENANT_ID"
          : "CONTROL_PLANE_API_TOKEN",
        message: "is required",
      },
    ]);
  }
  if (
    authEnabled &&
    !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
      values.CONTROL_PLANE_TENANT_ID!,
    )
  ) {
    throw new ConfigurationError([
      { field: "CONTROL_PLANE_TENANT_ID", message: "must be a valid UUID" },
    ]);
  }
  const deliveryEnabled = Boolean(values.INTERNAL_DELIVERY_URL || values.INTERNAL_SERVICE_TOKEN);
  if (deliveryEnabled && (!values.INTERNAL_DELIVERY_URL || !values.INTERNAL_SERVICE_TOKEN)) {
    throw new ConfigurationError([
      {
        field: values.INTERNAL_DELIVERY_URL ? "INTERNAL_SERVICE_TOKEN" : "INTERNAL_DELIVERY_URL",
        message: "is required",
      },
    ]);
  }
  if (deliveryEnabled && !z.url().safeParse(values.INTERNAL_DELIVERY_URL).success) {
    throw new ConfigurationError([
      { field: "INTERNAL_DELIVERY_URL", message: "must be a valid URL" },
    ]);
  }

  return Object.freeze({
    databaseUrl: new SecretValue(values.DATABASE_URL),
    opensearchUrl: new URL(values.OPENSEARCH_URL),
    objectStorage: Object.freeze({
      endpoint: new URL(values.OBJECT_STORAGE_ENDPOINT),
      accessKey: new SecretValue(values.OBJECT_STORAGE_ACCESS_KEY),
      secretKey: new SecretValue(values.OBJECT_STORAGE_SECRET_KEY),
      bucket: values.OBJECT_STORAGE_BUCKET,
    }),
    embedding: provider(values.EMBEDDING_BASE_URL, values.EMBEDDING_API_KEY, values.EMBEDDING_MODEL),
    rerank: provider(values.RERANK_BASE_URL, values.RERANK_API_KEY, values.RERANK_MODEL),
    llm: provider(values.LLM_BASE_URL, values.LLM_API_KEY, values.LLM_MODEL),
    vision: visionEnabled
      ? provider(values.VISION_BASE_URL!, values.VISION_API_KEY!, values.VISION_MODEL!)
      : undefined,
    auth: authEnabled
      ? Object.freeze({
          token: new SecretValue(values.CONTROL_PLANE_API_TOKEN!),
          tenantId: values.CONTROL_PLANE_TENANT_ID!,
        })
      : undefined,
    delivery: deliveryEnabled
      ? Object.freeze({
          baseUrl: new URL(values.INTERNAL_DELIVERY_URL!),
          token: new SecretValue(values.INTERNAL_SERVICE_TOKEN!),
        })
      : undefined,
  });
}
