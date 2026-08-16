import type { StructuredLogger } from "./logging.js";

export type AuditAction =
  | "auth.succeeded"
  | "auth.denied"
  | "kb.created"
  | "document.uploaded"
  | "source.downloaded";

export interface AuditEvent {
  readonly action: AuditAction;
  readonly subject: string;
  readonly tenantId: string;
  readonly target?: string;
  readonly outcome: "succeeded" | "denied";
  readonly requestId: string;
  readonly agentRunId?: string;
  readonly reason?: string;
}

export interface AuditSink {
  record(event: AuditEvent): void;
}

export class LoggingAuditSink implements AuditSink {
  constructor(private readonly logger: StructuredLogger) {}

  record(event: AuditEvent): void {
    this.logger.info("audit", {
      action: event.action,
      subject: event.subject,
      tenant_id: event.tenantId,
      target: event.target,
      outcome: event.outcome,
      request_id: event.requestId,
      ...(event.agentRunId ? { agent_run_id: event.agentRunId } : {}),
      ...(event.reason ? { reason: event.reason } : {}),
    });
  }
}

export class InMemoryAuditSink implements AuditSink {
  readonly #events: AuditEvent[] = [];

  record(event: AuditEvent): void {
    this.#events.push(event);
  }

  get events(): readonly AuditEvent[] {
    return this.#events;
  }
}
