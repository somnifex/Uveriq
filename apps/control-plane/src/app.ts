import Fastify, { type FastifyInstance, type FastifyRequest } from "fastify";
import multipart from "@fastify/multipart";

import type {
  ApiErrorResponse,
  CreateKnowledgeBaseRequest,
  PlatformCapabilities,
  PlatformHealthResponse,
  SearchRequest,
  SearchResponse,
} from "@uveriq/contracts";

import {
  canPerform,
  StaticBearerAuthenticator,
  type ApiAuthenticator,
  type ApiPrincipal,
  type AuthorizedAction,
} from "./auth.js";
import type { AppConfig } from "./config.js";
import {
  checkPlatformHealth,
  createInfrastructureProbes,
  invalidConfigurationHealth,
} from "./health.js";
import {
  DefaultLogger,
  newAgentRunId,
  resolveRequestId,
  type LoggerSink,
  type StructuredLogger,
} from "./logging.js";
import { InMemoryAuditSink, LoggingAuditSink, type AuditEvent, type AuditSink } from "./audit.js";
import { TokenBucketRateLimiter, type RateLimitConfig } from "./rate-limit.js";
import { PostgresKnowledgeBaseRepository } from "./knowledge-bases-postgres.js";
import {
  KnowledgeBaseConflictError,
  KnowledgeBaseInputError,
  KnowledgeBaseService,
} from "./knowledge-bases.js";
import {
  DocumentInputError,
  DocumentNotFoundError,
  DocumentServiceUnavailableError,
  InternalDocumentService,
  type DocumentService,
} from "./documents.js";
import { createPiSearchRuntime, type AgentSearchRuntime } from "./agent-search.js";
import {
  RuntimeCapabilityService,
  StaticCapabilityService,
  type CapabilityService,
} from "./capabilities.js";
import { InternalRetrievalService, type RetrievalService } from "./search.js";

declare module "fastify" {
  interface FastifyRequest {
    readonly correlation: RequestCorrelation;
  }
}

export interface RequestCorrelation {
  readonly requestId: string;
  readonly agentRunId?: string;
}

export interface RateLimitedAction {
  readonly action: string;
}

export interface BuildControlPlaneOptions {
  readonly config?: AppConfig;
  readonly healthCheck?: () => Promise<PlatformHealthResponse>;
  readonly authenticator?: ApiAuthenticator;
  readonly knowledgeBases?: KnowledgeBaseService;
  readonly documents?: DocumentService;
  readonly retrieval?: RetrievalService;
  readonly agentSearch?: AgentSearchRuntime;
  readonly capabilities?: PlatformCapabilities;
  readonly capabilityService?: CapabilityService;
  readonly logger?: StructuredLogger;
  readonly loggerSink?: LoggerSink;
  readonly auditSink?: AuditSink;
  readonly rateLimiter?: TokenBucketRateLimiter;
  readonly rateLimitConfig?: RateLimitConfig;
}

function errorBody(code: string, message: string): ApiErrorResponse {
  return { error: { code, message } };
}

const DEFAULT_RATE_LIMIT: RateLimitConfig = {
  capacity: 60,
  refillPerSecond: 10,
};

const RATE_LIMITED_PREFIXES = [
  "/v1/knowledge-bases",
  "/v1/source-files/",
] as const;

function isRateLimited(request: FastifyRequest): boolean {
  const url = request.url;
  return RATE_LIMITED_PREFIXES.some((prefix) => url.startsWith(prefix));
}

export function rateLimitConfig(): RateLimitConfig {
  return DEFAULT_RATE_LIMIT;
}

export function buildControlPlane(options: BuildControlPlaneOptions = {}): FastifyInstance {
  const logger =
    options.logger ??
    new DefaultLogger(options.loggerSink ?? new SilentLoggerSink(), { service: "control-plane" });
  const auditSink = options.auditSink ?? new LoggingAuditSink(logger);
  const rateLimiter =
    options.rateLimiter ??
    new TokenBucketRateLimiter(options.rateLimitConfig ?? DEFAULT_RATE_LIMIT);

  const app = Fastify({
    logger: false,
    ajv: { customOptions: { removeAdditional: false } },
  });

  app.addHook("onRequest", (request, _reply, done) => {
    const requestId = resolveRequestId(
      request.headers["x-request-id"] as string | undefined,
    );
    (request as FastifyRequest & { correlation: RequestCorrelation }).correlation = {
      requestId,
    };
    done();
  });

  app.addHook("onResponse", (request, reply, done) => {
    const correlation = (request as FastifyRequest & { correlation?: RequestCorrelation })
      .correlation;
    logger.info("request.completed", {
      request_id: correlation?.requestId,
      method: request.method,
      path: request.url,
      status: reply.statusCode,
      duration_ms: reply.elapsedTime ? Math.round(reply.elapsedTime) : undefined,
    });
    done();
  });

  app.addHook("onError", (request, _reply, error, done) => {
    const correlation = (request as FastifyRequest & { correlation?: RequestCorrelation })
      .correlation;
    logger.error("request.error", {
      request_id: correlation?.requestId,
      method: request.method,
      path: request.url,
      error: safeError(error),
    });
    done();
  });

  void app.register(multipart, {
    limits: { files: 1, fields: 2, parts: 3, fileSize: 50 * 1024 * 1024 },
  });
  app.setErrorHandler((error, request, reply) => {
    if (typeof error === "object" && error !== null && "validation" in error) {
      return reply.status(400).send(errorBody("invalid_request", "Request body is invalid."));
    }
    const correlation = request.correlation;
    logger.error("unhandled_error", {
      request_id: correlation?.requestId,
      error: safeError(error),
    });
    return reply.status(500).send(errorBody("internal_error", "The request could not be completed."));
  });

  const healthCheck =
    options.healthCheck ??
    (options.config
      ? () => checkPlatformHealth(createInfrastructureProbes(options.config!))
      : async () => invalidConfigurationHealth());
  const authenticator =
    options.authenticator ??
    (options.config?.auth
      ? new StaticBearerAuthenticator(
          options.config.auth.token.reveal(),
          options.config.auth.tenantId,
        )
      : undefined);
  const repository =
    !options.knowledgeBases && options.config
      ? new PostgresKnowledgeBaseRepository(options.config.databaseUrl.reveal())
      : undefined;
  const knowledgeBases =
    options.knowledgeBases ?? (repository ? new KnowledgeBaseService(repository) : undefined);
  const documents =
    options.documents ??
    (options.config?.delivery
      ? new InternalDocumentService(
          options.config.delivery.baseUrl,
          options.config.delivery.token.reveal(),
        )
      : undefined);
  const retrieval =
    options.retrieval ??
    (options.config?.delivery
      ? new InternalRetrievalService(
          options.config.delivery.baseUrl,
          options.config.delivery.token.reveal(),
        )
      : undefined);
  const agentSearch =
    options.agentSearch ??
    (options.config && retrieval ? createPiSearchRuntime(options.config, retrieval) : undefined);
  const capabilityService =
    options.capabilityService ??
    (options.capabilities
      ? new StaticCapabilityService(options.capabilities)
      : new RuntimeCapabilityService(retrieval, {
          embedding: options.config?.embedding.model ?? null,
          rerank: options.config?.rerank.model ?? null,
          llm: options.config?.llm.model ?? null,
          vision: options.config?.vision?.model ?? null,
        }, {
          graphConfigured: Boolean(agentSearch),
          vfsConfigured: Boolean(agentSearch),
        }));
  if (repository) {
    app.addHook("onClose", async () => repository.close());
  }

  const authenticate = (
    request: FastifyRequest,
  ): { principal?: ApiPrincipal; error?: { status: 401 | 403 | 429 | 503; body: ApiErrorResponse } } => {
    const authorization = request.headers.authorization;
    if (!authenticator) {
      return {
        error: {
          status: 503,
          body: errorBody("authentication_unavailable", "Workspace access is not configured."),
        },
      };
    }
    const principal = authenticator.authenticate(authorization);
    if (!principal) {
      auditSink.record(auditEvent(request, "auth.denied", principal, { outcome: "denied", reason: "invalid_credentials" }));
      return {
        error: {
          status: 401,
          body: errorBody("invalid_credentials", "Workspace access key is invalid."),
        },
      };
    }
    auditSink.record(auditEvent(request, "auth.succeeded", principal));
    return { principal };
  };

  const authorize = (
    request: FastifyRequest,
    principal: ApiPrincipal,
    action: AuthorizedAction,
    target?: string,
  ): { allowed: boolean; status?: 429 | 403; retryAfterMs?: number; body?: ApiErrorResponse } => {
    if (isRateLimited(request)) {
      const decision = rateLimiter.consume(rateKey(principal));
      if (!decision.allowed) {
        logger.warn("rate_limited", {
          request_id: request.correlation.requestId,
          subject: principal.subject,
          retry_after_ms: decision.retryAfterMs,
        });
        return {
          allowed: false,
          status: 429,
          retryAfterMs: decision.retryAfterMs,
          body: errorBody("rate_limited", "Request rate limit exceeded."),
        };
      }
    }
    if (!canPerform(principal, action)) {
      auditSink.record(
        auditEvent(request, "auth.denied", principal, {
          outcome: "denied",
          reason: `insufficient_role:${action}`,
          target,
        }),
      );
      return {
        allowed: false,
        status: 403,
        body: errorBody("forbidden", "This action is not permitted for your role."),
      };
    }
    return { allowed: true };
  };

  const authAndAuthorize = (
    request: FastifyRequest,
    action: AuthorizedAction,
    target?: string,
  ): {
    principal?: ApiPrincipal;
    error?: { status: 401 | 403 | 429 | 503; body: ApiErrorResponse; retryAfterMs?: number };
  } => {
    const auth = authenticate(request);
    if (auth.error) return auth;
    const principal = auth.principal!;
    const authz = authorize(request, principal, action, target);
    if (!authz.allowed) {
      const error: {
        status: 401 | 403 | 429 | 503;
        body: ApiErrorResponse;
        retryAfterMs?: number;
      } = { status: authz.status!, body: authz.body! };
      if (authz.retryAfterMs !== undefined) {
        error.retryAfterMs = authz.retryAfterMs;
      }
      return { error };
    }
    return { principal };
  };

  function sendAuthError(
    reply: import("fastify").FastifyReply,
    error: { status: 401 | 403 | 429 | 503; body: ApiErrorResponse; retryAfterMs?: number },
  ): import("fastify").FastifyReply {
    if (error.status === 401) reply.header("www-authenticate", "Bearer");
    if (error.status === 429) {
      reply.header("retry-after", String(Math.max(1, Math.ceil((error.retryAfterMs ?? 1000) / 1000))));
    }
    return reply.status(error.status).send(error.body);
  }

  app.get("/health", async (_request, reply) => {
    const health = await healthCheck();
    return reply.status(health.status === "ready" ? 200 : 503).send(health);
  });

  app.get("/v1/knowledge-bases", async (request, reply) => {
    const access = authAndAuthorize(request, "kb.list");
    if (access.error) return sendAuthError(reply, access.error);
    if (!knowledgeBases) {
      return reply.status(503).send(errorBody("service_unavailable", "Knowledge service is unavailable."));
    }
    try {
      const items = await knowledgeBases.list(access.principal!.tenantId);
      return reply.send({ items });
    } catch (error) {
      logger.error("kb.list_failed", {
        request_id: request.correlation.requestId,
        error: safeError(error),
      });
      return reply.status(503).send(errorBody("service_unavailable", "Knowledge service is unavailable."));
    }
  });

  app.post<{ Body: CreateKnowledgeBaseRequest }>(
    "/v1/knowledge-bases",
    {
      schema: {
        body: {
          type: "object",
          additionalProperties: false,
          required: ["slug", "name"],
          properties: {
            slug: { type: "string", minLength: 1, maxLength: 63 },
            name: { type: "string", minLength: 1, maxLength: 200 },
          },
        },
      },
    },
    async (request, reply) => {
      const access = authAndAuthorize(request, "kb.create");
      if (access.error) return sendAuthError(reply, access.error);
      if (!knowledgeBases) {
        return reply.status(503).send(errorBody("service_unavailable", "Knowledge service is unavailable."));
      }
      try {
        const result = await knowledgeBases.create(access.principal!.tenantId, request.body);
        auditSink.record(
          auditEvent(request, "kb.created", access.principal!, { target: result.item.id }),
        );
        return reply.status(result.created ? 201 : 200).send(result.item);
      } catch (error) {
        if (error instanceof KnowledgeBaseInputError) {
          return reply.status(400).send(errorBody("invalid_request", error.message));
        }
        if (error instanceof KnowledgeBaseConflictError) {
          return reply.status(409).send(errorBody("slug_conflict", error.message));
        }
        logger.error("kb.create_failed", {
          request_id: request.correlation.requestId,
          error: safeError(error),
        });
        return reply.status(503).send(errorBody("service_unavailable", "Knowledge service is unavailable."));
      }
    },
  );

  app.get<{ Params: { knowledgeBaseId: string } }>(
    "/v1/knowledge-bases/:knowledgeBaseId/documents",
    async (request, reply) => {
      const access = authAndAuthorize(request, "document.list", request.params.knowledgeBaseId);
      if (access.error) return sendAuthError(reply, access.error);
      if (!documents) {
        return reply.status(503).send(errorBody("service_unavailable", "Document delivery is unavailable."));
      }
      try {
        return reply.send(
          await documents.list(access.principal!.tenantId, request.params.knowledgeBaseId),
        );
      } catch (error) {
        if (error instanceof DocumentNotFoundError) {
          return reply.status(404).send(errorBody("not_found", error.message));
        }
        logger.error("document.list_failed", {
          request_id: request.correlation.requestId,
          error: safeError(error),
        });
        return reply.status(503).send(errorBody("service_unavailable", "Document delivery is unavailable."));
      }
    },
  );

  app.post<{ Params: { knowledgeBaseId: string } }>(
    "/v1/knowledge-bases/:knowledgeBaseId/documents",
    async (request, reply) => {
      const access = authAndAuthorize(request, "document.upload", request.params.knowledgeBaseId);
      if (access.error) return sendAuthError(reply, access.error);
      if (!documents) {
        return reply.status(503).send(errorBody("service_unavailable", "Document delivery is unavailable."));
      }
      let title: string | undefined;
      let externalKey: string | undefined;
      let file: { filename: string; mimetype: string; content: Buffer } | undefined;
      try {
        for await (const part of request.parts()) {
          if (part.type === "file") {
            if (file) throw new DocumentInputError("Only one file may be uploaded.");
            file = {
              filename: part.filename,
              mimetype: part.mimetype,
              content: await part.toBuffer(),
            };
          } else if (part.fieldname === "title") {
            title = String(part.value);
          } else if (part.fieldname === "external_key") {
            externalKey = String(part.value);
          }
        }
      } catch (error) {
        if (error instanceof DocumentInputError) {
          return reply.status(400).send(errorBody("invalid_request", error.message));
        }
        return reply.status(400).send(errorBody("invalid_request", "Upload form is invalid."));
      }
      if (!file || !title?.trim() || !externalKey?.trim()) {
        return reply.status(400).send(errorBody("invalid_request", "File, title, and external_key are required."));
      }
      try {
        const item = await documents.upload(
          access.principal!.tenantId,
          request.params.knowledgeBaseId,
          {
            title: title.trim(),
            externalKey: externalKey.trim(),
            filename: file.filename,
            mediaType: file.mimetype,
            content: file.content,
          },
        );
        auditSink.record(
          auditEvent(request, "document.uploaded", access.principal!, {
            target: item.document_id,
          }),
        );
        return reply.status(201).send(item);
      } catch (error) {
        if (error instanceof DocumentInputError) {
          return reply.status(400).send(errorBody("invalid_request", error.message));
        }
        if (error instanceof DocumentNotFoundError) {
          return reply.status(404).send(errorBody("not_found", error.message));
        }
        if (error instanceof DocumentServiceUnavailableError) {
          return reply.status(503).send(errorBody("service_unavailable", error.message));
        }
        logger.error("document.upload_failed", {
          request_id: request.correlation.requestId,
          error: safeError(error),
        });
        return reply.status(503).send(errorBody("service_unavailable", "Document delivery is unavailable."));
      }
    },
  );

  app.get<{ Params: { jobId: string } }>("/v1/jobs/:jobId", async (request, reply) => {
    const access = authAndAuthorize(request, "job.read", request.params.jobId);
    if (access.error) return sendAuthError(reply, access.error);
    if (!documents) {
      return reply.status(503).send(errorBody("service_unavailable", "Document delivery is unavailable."));
    }
    try {
      return reply.send(await documents.getJob(access.principal!.tenantId, request.params.jobId));
    } catch (error) {
      if (error instanceof DocumentNotFoundError) {
        return reply.status(404).send(errorBody("not_found", error.message));
      }
      logger.error("job.read_failed", {
        request_id: request.correlation.requestId,
        error: safeError(error),
      });
      return reply.status(503).send(errorBody("service_unavailable", "Document delivery is unavailable."));
    }
  });

  app.get<{ Params: { sourceFileId: string } }>(
    "/v1/source-files/:sourceFileId",
    async (request, reply) => {
      const access = authAndAuthorize(request, "source.read", request.params.sourceFileId);
      if (access.error) return sendAuthError(reply, access.error);
      if (!documents) {
        return reply.status(503).send(errorBody("service_unavailable", "Document delivery is unavailable."));
      }
      try {
        const source = await documents.getSource(
          access.principal!.tenantId,
          request.params.sourceFileId,
        );
        auditSink.record(
          auditEvent(request, "source.downloaded", access.principal!, {
            target: request.params.sourceFileId,
          }),
        );
        return reply
          .header("content-type", source.mediaType)
          .header("content-disposition", source.disposition)
          .send(source.content);
      } catch (error) {
        if (error instanceof DocumentNotFoundError) {
          return reply.status(404).send(errorBody("not_found", error.message));
        }
        logger.error("source.read_failed", {
          request_id: request.correlation.requestId,
          error: safeError(error),
        });
        return reply.status(503).send(errorBody("service_unavailable", "Document delivery is unavailable."));
      }
    },
  );

  app.post<{
    Params: { knowledgeBaseId: string };
    Body: SearchRequest;
  }>(
    "/v1/knowledge-bases/:knowledgeBaseId/search",
    {
      schema: {
        body: {
          type: "object",
          additionalProperties: false,
          required: ["query"],
          properties: {
            query: { type: "string", minLength: 1, maxLength: 4_000 },
            route: { type: "string", enum: ["fast", "auto", "deep"] },
            limit: { type: "integer", minimum: 1, maximum: 100 },
          },
        },
      },
    },
    async (request, reply) => {
      const access = authAndAuthorize(request, "search", request.params.knowledgeBaseId);
      if (access.error) return sendAuthError(reply, access.error);
      if (!retrieval) {
        return reply.status(503).send(errorBody("service_unavailable", "Retrieval is unavailable."));
      }
      const route = request.body.route ?? "fast";
      const tenantId = access.principal!.tenantId;
      const correlation = request.correlation;
      if (route !== "fast") {
        (request as FastifyRequest & { correlation: RequestCorrelation }).correlation = {
          requestId: correlation.requestId,
          agentRunId: newAgentRunId(),
        };
      }
      logger.info("search.started", {
        request_id: correlation.requestId,
        ...(request.correlation.agentRunId ? { agent_run_id: request.correlation.agentRunId } : {}),
        tenant_id: tenantId,
        route,
      });
      try {
        const response = await retrieval.search(
          tenantId,
          request.params.knowledgeBaseId,
          request.body.query.trim(),
          request.body.limit ?? 10,
        );
        const correlated: SearchResponse = {
          ...response,
          meta: { ...response.meta, request_id: correlation.requestId },
        };
        if (route === "fast") return reply.send(correlated);
        if (!agentSearch) {
          return reply.send(degradedSearch(correlated, "agent_route_unavailable"));
        }
        try {
          const run = await agentSearch.run({
            query: request.body.query,
            route,
            tenantId,
            knowledgeBaseId: request.params.knowledgeBaseId,
          });
          const warnings =
            run.stopReason === "completed"
              ? correlated.meta.warnings
              : [...correlated.meta.warnings, `agent_${run.stopReason}`];
          const agentTrace = run.trace.map((step) => ({
            tool: step.tool,
            status: step.status === "succeeded" ? ("succeeded" as const) : ("degraded" as const),
            duration_ms: step.durationMs,
            result_count: step.resultCount,
            input_summary: "bounded Pi retrieval tool",
          }));
          if (run.selection.length === 0) {
            return reply.send(degradedSearch(correlated, "pi_selection_unavailable"));
          }
          const assembled = await retrieval.assemble(
            tenantId,
            request.params.knowledgeBaseId,
            request.body.query.trim(),
            run.selection.map((item) => ({
              document_id: item.document_id,
              document_version_id: item.document_version_id,
              title: item.title,
              score: item.score,
              chunk_ids: item.chunk_ids,
              snippet: item.snippet,
            })),
          );
          const assembledCorrelated: SearchResponse = {
            ...assembled,
            meta: {
              ...assembled.meta,
              request_id: correlation.requestId,
              route,
              warnings,
              trace: [...agentTrace, ...assembled.meta.trace],
            },
          };
          logger.info("search.completed", {
            request_id: correlation.requestId,
            ...(request.correlation.agentRunId ? { agent_run_id: request.correlation.agentRunId } : {}),
            route,
            turns: run.turns,
            tool_calls: run.toolCalls,
            stop_reason: run.stopReason,
          });
          return reply.send(assembledCorrelated);
        } catch (error) {
          logger.warn("agent_search_failed", {
            request_id: correlation.requestId,
            ...(request.correlation.agentRunId ? { agent_run_id: request.correlation.agentRunId } : {}),
            error: safeError(error),
          });
          return reply.send(degradedSearch(correlated, "agent_route_unavailable"));
        }
      } catch (error) {
        if (error instanceof DocumentInputError) {
          return reply.status(400).send(errorBody("invalid_request", error.message));
        }
        if (error instanceof DocumentNotFoundError) {
          return reply.status(404).send(errorBody("not_found", error.message));
        }
        logger.error("search.failed", {
          request_id: correlation.requestId,
          error: safeError(error),
        });
        return reply.status(503).send(errorBody("service_unavailable", "Retrieval is unavailable."));
      }
    },
  );

  app.get<{ Params: { projectionId: string } }>(
    "/v1/projections/:projectionId/chunks",
    async (request, reply) => {
      const access = authAndAuthorize(request, "projection.read", request.params.projectionId);
      if (access.error) return sendAuthError(reply, access.error);
      if (!retrieval) {
        return reply.status(503).send(errorBody("service_unavailable", "Retrieval is unavailable."));
      }
      try {
        return reply.send(
          await retrieval.preview(access.principal!.tenantId, request.params.projectionId),
        );
      } catch (error) {
        if (error instanceof DocumentNotFoundError) {
          return reply.status(404).send(errorBody("not_found", error.message));
        }
        logger.error("projection.read_failed", {
          request_id: request.correlation.requestId,
          error: safeError(error),
        });
        return reply.status(503).send(errorBody("service_unavailable", "Chunk preview is unavailable."));
      }
    },
  );

  app.get<{ Querystring: { knowledge_base_id?: string } }>(
    "/v1/settings/capabilities",
    async (request, reply) => {
      const access = authAndAuthorize(request, "capabilities.read");
      if (access.error) return sendAuthError(reply, access.error);
      return reply.send(
        await capabilityService.read({
          tenantId: access.principal!.tenantId,
          ...(request.query.knowledge_base_id
            ? { knowledgeBaseId: request.query.knowledge_base_id }
            : {}),
        }),
      );
    },
  );

  return app;
}

function degradedSearch(response: SearchResponse, warning: string): SearchResponse {
  return {
    ...response,
    meta: {
      ...response.meta,
      route: "fast",
      warnings: [...response.meta.warnings, warning],
    },
  };
}

function auditEvent(
  request: FastifyRequest,
  action: AuditEvent["action"],
  principal: ApiPrincipal | undefined,
  overrides: {
    outcome?: AuditEvent["outcome"];
    target?: string | undefined;
    reason?: string | undefined;
  } = {},
): AuditEvent {
  const correlation = (request as FastifyRequest & { correlation?: RequestCorrelation }).correlation;
  const outcome = overrides.outcome ?? "succeeded";
  const subject = principal?.subject ?? "unknown";
  const tenantId = principal?.tenantId ?? "unknown";
  const requestId = correlation?.requestId ?? "unknown";
  const agentRunId = correlation?.agentRunId;
  const target = overrides.target;
  const reason = overrides.reason;
  return {
    action,
    subject,
    tenantId,
    outcome,
    requestId,
    ...(agentRunId !== undefined ? { agentRunId } : {}),
    ...(target !== undefined ? { target } : {}),
    ...(reason !== undefined ? { reason } : {}),
  };
}

function rateKey(principal: ApiPrincipal): string {
  return `${principal.tenantId}:${principal.subject}`;
}

function safeError(error: unknown): string {
  if (error instanceof Error) return `${error.name}: ${error.message}`;
  return "unknown_error";
}

class SilentLoggerSink implements LoggerSink {
  write(_record: Record<string, unknown>): void {
    // Default no-op sink keeps the control plane silent unless a real sink is configured.
  }
}

export { InMemoryAuditSink };
