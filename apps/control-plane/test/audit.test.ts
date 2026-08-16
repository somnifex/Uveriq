import assert from "node:assert/strict";
import test from "node:test";

import { DefaultLogger } from "../src/logging.js";
import { InMemoryAuditSink, LoggingAuditSink } from "../src/audit.js";

test("logging audit sink records a safe audit event without credentials", () => {
  const captured: Record<string, unknown>[] = [];
  const logger = new DefaultLogger({
    write: (record) => captured.push(record),
  });
  const sink = new LoggingAuditSink(logger);
  sink.record({
    action: "auth.denied",
    subject: "subject-1",
    tenantId: "tenant-1",
    outcome: "denied",
    requestId: "req-1",
    reason: "insufficient_role",
    target: "kb-1",
  });
  assert.equal(captured.length, 1);
  const record = captured[0]!;
  assert.equal(record.action, "auth.denied");
  assert.equal(record.subject, "subject-1");
  assert.equal(record.outcome, "denied");
  assert.equal(record.request_id, "req-1");
  const body = JSON.stringify(record);
  assert.doesNotMatch(body, /secret|token|bearer/i);
});

test("in-memory audit sink preserves insertion order", () => {
  const sink = new InMemoryAuditSink();
  sink.record({
    action: "kb.created",
    subject: "s",
    tenantId: "t",
    outcome: "succeeded",
    requestId: "r1",
  });
  sink.record({
    action: "document.uploaded",
    subject: "s",
    tenantId: "t",
    outcome: "succeeded",
    requestId: "r2",
  });
  assert.equal(sink.events.length, 2);
  assert.equal(sink.events[0]!.action, "kb.created");
  assert.equal(sink.events[1]!.action, "document.uploaded");
});
