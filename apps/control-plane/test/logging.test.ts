import assert from "node:assert/strict";
import test from "node:test";

import {
  DefaultLogger,
  fingerprintToken,
  resolveRequestId,
  type LoggerSink,
} from "../src/logging.js";

class CaptureSink implements LoggerSink {
  readonly records: Record<string, unknown>[] = [];
  write(record: Record<string, unknown>): void {
    this.records.push(record);
  }
}

test("structured logger emits JSON records with level, event, and timestamp", () => {
  const sink = new CaptureSink();
  const logger = new DefaultLogger(sink);
  logger.info("search.completed", { request_id: "r1", duration_ms: 12 });
  assert.equal(sink.records.length, 1);
  const record = sink.records[0]!;
  assert.equal(record.level, "info");
  assert.equal(record.event, "search.completed");
  assert.equal(record.request_id, "r1");
  assert.equal(record.duration_ms, 12);
  assert.ok(typeof record.ts === "string");
});

test("child logger merges base and override fields without mutating the parent", () => {
  const sink = new CaptureSink();
  const parent = new DefaultLogger(sink, { service: "control-plane" });
  const child = parent.child({ request_id: "r2" });
  child.info("request.start");
  assert.equal(sink.records[0]!.service, "control-plane");
  assert.equal(sink.records[0]!.request_id, "r2");
  parent.info("other");
  assert.equal(sink.records[1]!.request_id, undefined);
});

test("logger redacts secret-shaped keys and bearer tokens", () => {
  const sink = new CaptureSink();
  const logger = new DefaultLogger(sink);
  logger.info("auth", {
    authorization: "Bearer super-secret-token",
    api_key: "sk-abcdef1234567890",
    database_url: "postgres://user:hunter2@host/db",
    query: "what is the retention policy",
  });
  const body = JSON.stringify(sink.records[0]!);
  assert.equal(sink.records[0]!.authorization, "[REDACTED]");
  assert.equal(sink.records[0]!.api_key, "[REDACTED]");
  assert.doesNotMatch(body, /super-secret-token|hunter2/);
  assert.equal(sink.records[0]!.query, "what is the retention policy");
});

test("logger does not emit below the minimum level", () => {
  const sink = new CaptureSink();
  const logger = new DefaultLogger(sink, {}, "warn");
  logger.info("ignored");
  logger.warn("kept");
  assert.equal(sink.records.length, 1);
  assert.equal(sink.records[0]!.event, "kept");
});

test("resolveRequestId echoes a valid caller header and falls back to a uuid", () => {
  const echoed = resolveRequestId("req-123-abc");
  assert.equal(echoed, "req-123-abc");
  const generated = resolveRequestId(undefined);
  assert.ok(/^[0-9a-f-]{36}$/.test(generated));
  const rejected = resolveRequestId("bad value! and way too long".repeat(20));
  assert.notEqual(rejected, "bad value! and way too long".repeat(20));
  assert.ok(/^[0-9a-f-]{36}$/.test(rejected));
});

test("fingerprintToken returns a stable short non-reversible digest", () => {
  const token = "very-secret-bearer-token";
  const first = fingerprintToken(token);
  const second = fingerprintToken(token);
  assert.equal(first, second);
  assert.equal(first.length, 16);
  assert.doesNotMatch(first, /secret|token/);
  assert.notEqual(first, fingerprintToken("different-token"));
});
