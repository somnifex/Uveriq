import { createHash, randomUUID } from "node:crypto";

export type LogLevel = "debug" | "info" | "warn" | "error";

export interface LogFields {
  readonly [key: string]: unknown;
}

const SECRET_KEY_PATTERN =
  /^(authorization|.*api[_-]?key|.*token|.*secret.*|password|.*credential.*)$/i;

const SECRET_VALUE_PATTERN =
  /(:\/\/[^/\s:]+:)[^@\s]+(@)|(bearer\s+\S+|sk-[A-Za-z0-9_-]+|[A-Za-z0-9_-]{32,})/gi;

function redactString(value: string): string {
  return value.replace(SECRET_VALUE_PATTERN, (match, urlPrefix) => {
    if (urlPrefix !== undefined) {
      return `${urlPrefix}[REDACTED]@`;
    }
    return "[REDACTED]";
  });
}

function redactValue(value: unknown, depth = 0): unknown {
  if (depth > 6) return "[truncated]";
  if (value === null || value === undefined) return value;
  if (typeof value === "string") return redactString(value);
  if (typeof value === "number" || typeof value === "boolean") return value;
  if (value instanceof Date) return value.toISOString();
  if (Array.isArray(value)) {
    return value.length > 100 ? "[truncated]" : value.map((item) => redactValue(item, depth + 1));
  }
  if (typeof value === "object") {
    const redacted: Record<string, unknown> = {};
    for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
      if (SECRET_KEY_PATTERN.test(key)) {
        redacted[key] = "[REDACTED]";
        continue;
      }
      redacted[key] = redactValue(item, depth + 1);
    }
    return redacted;
  }
  return "[unserializable]";
}

export interface StructuredLogger {
  log(level: LogLevel, event: string, fields?: LogFields): void;
  debug(event: string, fields?: LogFields): void;
  info(event: string, fields?: LogFields): void;
  warn(event: string, fields?: LogFields): void;
  error(event: string, fields?: LogFields): void;
  child(fields: LogFields): StructuredLogger;
}

export interface LoggerSink {
  write(record: Record<string, unknown>): void;
}

export class ConsoleLoggerSink implements LoggerSink {
  write(record: Record<string, unknown>): void {
    const line = JSON.stringify(record);
    const level = record.level;
    if (level === "error") console.error(line);
    else if (level === "warn") console.warn(line);
    else console.log(line);
  }
}

export class DefaultLogger implements StructuredLogger {
  readonly #sink: LoggerSink;
  readonly #base: LogFields;
  readonly #min: LogLevel;

  constructor(
    sink: LoggerSink = new ConsoleLoggerSink(),
    base: LogFields = {},
    min: LogLevel = "info",
  ) {
    this.#sink = sink;
    this.#base = Object.freeze({ ...base });
    this.#min = min;
  }

  child(fields: LogFields): StructuredLogger {
    return new DefaultLogger(this.#sink, { ...this.#base, ...fields }, this.#min);
  }

  log(level: LogLevel, event: string, fields?: LogFields): void {
    if (LEVEL_ORDER[level] < LEVEL_ORDER[this.#min]) return;
    const record = { ...this.#base, ...(fields ?? {}), level, event, ts: new Date().toISOString() };
    this.#sink.write(redactValue(record) as Record<string, unknown>);
  }

  debug(event: string, fields?: LogFields): void {
    this.log("debug", event, fields);
  }
  info(event: string, fields?: LogFields): void {
    this.log("info", event, fields);
  }
  warn(event: string, fields?: LogFields): void {
    this.log("warn", event, fields);
  }
  error(event: string, fields?: LogFields): void {
    this.log("error", event, fields);
  }
}

const LEVEL_ORDER: Record<LogLevel, number> = { debug: 0, info: 1, warn: 2, error: 3 };

export interface RequestCorrelation {
  readonly requestId: string;
  readonly agentRunId?: string;
}

export function resolveRequestId(headerValue: string | undefined): string {
  const candidate = headerValue?.trim();
  if (candidate && candidate.length <= 128 && /^[A-Za-z0-9_-]+$/.test(candidate)) {
    return candidate;
  }
  return randomUUID();
}

export function newAgentRunId(): string {
  return randomUUID();
}

export function fingerprintToken(token: string): string {
  return createHash("sha256").update(token, "utf8").digest("hex").slice(0, 16);
}
