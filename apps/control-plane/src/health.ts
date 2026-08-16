import type {
  HealthDependencyName,
  HealthFailureCode,
  PlatformHealthResponse,
} from "@pi-rag/contracts";
import { Client } from "pg";

import type { AppConfig } from "./config.js";

export interface HealthProbe {
  readonly name: Exclude<HealthDependencyName, "configuration">;
  readonly check: () => Promise<void>;
}

export interface HealthCheckOptions {
  readonly timeoutMs?: number;
}

class HealthTimeoutError extends Error {}
class HealthResponseError extends Error {}

function failureCode(error: unknown): HealthFailureCode {
  if (error instanceof HealthTimeoutError || (error instanceof Error && error.name === "TimeoutError")) {
    return "timeout";
  }
  if (error instanceof HealthResponseError) {
    return "invalid_response";
  }
  return "connection_failed";
}

async function boundedCheck(check: () => Promise<void>, timeoutMs: number): Promise<void> {
  let timeout: NodeJS.Timeout | undefined;
  try {
    await Promise.race([
      check(),
      new Promise<never>((_, reject) => {
        timeout = setTimeout(() => reject(new HealthTimeoutError()), timeoutMs);
      }),
    ]);
  } finally {
    if (timeout) {
      clearTimeout(timeout);
    }
  }
}

async function checkHttp(url: URL, timeoutMs: number): Promise<void> {
  const response = await fetch(url, { signal: AbortSignal.timeout(timeoutMs) });
  if (!response.ok) {
    throw new HealthResponseError();
  }
  await response.body?.cancel();
}

export function createInfrastructureProbes(config: AppConfig, timeoutMs = 2_000): readonly HealthProbe[] {
  return [
    {
      name: "postgresql",
      check: async () => {
        const client = new Client({
          connectionString: config.databaseUrl.reveal(),
          connectionTimeoutMillis: timeoutMs,
          query_timeout: timeoutMs,
          statement_timeout: timeoutMs,
        });
        let connected = false;
        try {
          await client.connect();
          connected = true;
          await client.query("select 1");
        } finally {
          if (connected) {
            await client.end();
          }
        }
      },
    },
    {
      name: "opensearch",
      check: () => checkHttp(new URL("/_cluster/health?wait_for_status=yellow", config.opensearchUrl), timeoutMs),
    },
    {
      name: "object_storage",
      check: () => checkHttp(config.objectStorage.endpoint, timeoutMs),
    },
  ];
}

export async function checkPlatformHealth(
  probes: readonly HealthProbe[],
  options: HealthCheckOptions = {},
): Promise<PlatformHealthResponse> {
  const timeoutMs = options.timeoutMs ?? 2_000;
  const dependencies: PlatformHealthResponse["dependencies"] = {
    configuration: { status: "ready" },
    postgresql: { status: "not_checked" },
    opensearch: { status: "not_checked" },
    object_storage: { status: "not_checked" },
  };

  await Promise.all(
    probes.map(async ({ name, check }) => {
      try {
        await boundedCheck(check, timeoutMs);
        dependencies[name] = { status: "ready" };
      } catch (error) {
        dependencies[name] = { status: "unavailable", code: failureCode(error) };
      }
    }),
  );

  const ready = Object.values(dependencies).every(({ status }) => status === "ready");
  return { status: ready ? "ready" : "degraded", dependencies };
}

export function invalidConfigurationHealth(): PlatformHealthResponse {
  return {
    status: "degraded",
    dependencies: {
      configuration: { status: "unavailable", code: "invalid_configuration" },
      postgresql: { status: "not_checked" },
      opensearch: { status: "not_checked" },
      object_storage: { status: "not_checked" },
    },
  };
}
