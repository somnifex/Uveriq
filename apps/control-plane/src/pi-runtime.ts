import {
  agentLoop,
  type AgentContext,
  type AgentEvent,
  type AgentTool,
  type StreamFn,
} from "@earendil-works/pi-agent-core";
import type { Api, AssistantMessage, Message, Model } from "@earendil-works/pi-ai";
import { Type, type TSchema } from "typebox";

export type PiRoute = "fast" | "auto" | "deep";

export interface PiScope {
  readonly tenantId: string;
  readonly knowledgeBaseId: string;
}

export interface PiSelectionCandidate {
  readonly document_id: string;
  readonly document_version_id: string;
  readonly title: string;
  readonly score: number;
  readonly chunk_ids: readonly string[];
  readonly snippet: string;
}

export interface PiToolPayload {
  readonly data: unknown;
  readonly resultCount: number;
  readonly candidates?: readonly PiSelectionCandidate[];
  readonly selectedChunkIds?: readonly string[];
}

export type PiToolHandler = (
  arguments_: Readonly<Record<string, unknown>>,
  scope: PiScope,
  signal: AbortSignal,
) => Promise<PiToolPayload>;

export interface PiKnowledgeVfsTools {
  readonly list: PiToolHandler;
  readonly find: PiToolHandler;
  readonly grep: PiToolHandler;
  readonly read: PiToolHandler;
  readonly inspect: PiToolHandler;
}

export interface PiRetrievalTools {
  readonly hybridSearch: PiToolHandler;
  readonly readEvidence: PiToolHandler;
  readonly deepSearch?: PiToolHandler;
  readonly graphSearch?: PiToolHandler;
  readonly knowledgeVfs?: PiKnowledgeVfsTools;
}

export interface PiRoutePolicy {
  readonly maxTurns: number;
  readonly maxToolCalls: number;
  readonly timeoutMs: number;
  readonly maxToolResultBytes: number;
  readonly maxCumulativeResultBytes: number;
}

export const piRoutePolicies: Readonly<Record<PiRoute, PiRoutePolicy>> = {
  fast: { maxTurns: 3, maxToolCalls: 2, timeoutMs: 5_000, maxToolResultBytes: 64_000, maxCumulativeResultBytes: 128_000 },
  auto: { maxTurns: 5, maxToolCalls: 6, timeoutMs: 10_000, maxToolResultBytes: 128_000, maxCumulativeResultBytes: 256_000 },
  deep: { maxTurns: 8, maxToolCalls: 12, timeoutMs: 20_000, maxToolResultBytes: 256_000, maxCumulativeResultBytes: 512_000 },
};

export interface PiTraceStep {
  readonly tool: string;
  readonly status: "succeeded" | "failed" | "blocked";
  readonly durationMs: number;
  readonly resultCount: number;
}

export interface PiRunResult {
  readonly route: PiRoute;
  readonly finalText: string;
  readonly turns: number;
  readonly toolCalls: number;
  readonly stopReason: "completed" | "turn_budget" | "tool_budget" | "timeout";
  readonly trace: readonly PiTraceStep[];
  readonly selection: readonly PiSelectionCandidate[];
}

interface PiRuntimeOptions {
  readonly model: Model<Api>;
  readonly streamFn: StreamFn;
  readonly tools: PiRetrievalTools;
  readonly tighterPolicies?: Partial<
    Record<PiRoute, Partial<PiRoutePolicy>>
  >;
}

const searchParameters = Type.Object({
  query: Type.String({ minLength: 1, maxLength: 4_000 }),
  limit: Type.Optional(Type.Integer({ minimum: 1, maximum: 100 })),
});

const evidenceParameters = Type.Object({
  chunk_ids: Type.Array(Type.String({ minLength: 1 }), { maxItems: 20 }),
});

const listParameters = Type.Object({
  path: Type.Optional(Type.String({ minLength: 1, maxLength: 500 })),
  limit: Type.Optional(Type.Integer({ minimum: 1, maximum: 100 })),
});

const findParameters = Type.Object({
  query: Type.String({ minLength: 1, maxLength: 500 }),
  limit: Type.Optional(Type.Integer({ minimum: 1, maximum: 50 })),
});

const grepParameters = Type.Object({
  query: Type.String({ minLength: 1, maxLength: 500 }),
  limit: Type.Optional(Type.Integer({ minimum: 1, maximum: 50 })),
  snippet_chars: Type.Optional(Type.Integer({ minimum: 1, maximum: 1_000 })),
});

const readParameters = Type.Object({
  path: Type.String({ minLength: 1, maxLength: 500 }),
  offset: Type.Optional(Type.Integer({ minimum: 0 })),
  max_chars: Type.Optional(Type.Integer({ minimum: 1, maximum: 32_000 })),
});

const inspectParameters = Type.Object({
  path: Type.String({ minLength: 1, maxLength: 500 }),
});

const graphParameters = Type.Object({
  query: Type.String({ minLength: 1, maxLength: 500 }),
  max_hops: Type.Optional(Type.Integer({ minimum: 1, maximum: 2 })),
  limit: Type.Optional(Type.Integer({ minimum: 1, maximum: 50 })),
});

function textFrom(message: AssistantMessage): string {
  return message.content
    .filter((item) => item.type === "text")
    .map((item) => item.text)
    .join("");
}

function tightenedPolicy(
  route: PiRoute,
  overrides: PiRuntimeOptions["tighterPolicies"],
): PiRoutePolicy {
  const base = piRoutePolicies[route];
  const override = overrides?.[route];
  const tighten = (value: number | undefined, maximum: number): number =>
    value === undefined || !Number.isFinite(value)
      ? maximum
      : Math.min(maximum, Math.max(1, Math.floor(value)));
  return {
    maxTurns: tighten(override?.maxTurns, base.maxTurns),
    maxToolCalls: tighten(override?.maxToolCalls, base.maxToolCalls),
    timeoutMs: tighten(override?.timeoutMs, base.timeoutMs),
    maxToolResultBytes: tighten(
      override?.maxToolResultBytes,
      base.maxToolResultBytes,
    ),
    maxCumulativeResultBytes: tighten(
      override?.maxCumulativeResultBytes,
      base.maxCumulativeResultBytes,
    ),
  };
}

function withAbort<T>(operation: Promise<T>, signal: AbortSignal): Promise<T> {
  if (signal.aborted) return Promise.reject(signal.reason);
  return new Promise<T>((resolve, reject) => {
    const onAbort = () => reject(signal.reason);
    signal.addEventListener("abort", onAbort, { once: true });
    operation.then(
      (value) => {
        signal.removeEventListener("abort", onAbort);
        resolve(value);
      },
      (error: unknown) => {
        signal.removeEventListener("abort", onAbort);
        reject(error);
      },
    );
  });
}

export class PiRetrievalRuntime {
  readonly #model: Model<Api>;
  readonly #streamFn: StreamFn;
  readonly #handlers: PiRetrievalTools;
  readonly #tighterPolicies: PiRuntimeOptions["tighterPolicies"];

  constructor(options: PiRuntimeOptions) {
    this.#model = options.model;
    this.#streamFn = options.streamFn;
    this.#handlers = options.tools;
    this.#tighterPolicies = options.tighterPolicies;
  }

  async run(input: {
    readonly query: string;
    readonly route: PiRoute;
    readonly scope: PiScope;
  }): Promise<PiRunResult> {
    const policy = tightenedPolicy(input.route, this.#tighterPolicies);
    const controller = new AbortController();
    const trace: PiTraceStep[] = [];
    const discoveredCandidates = new Map<string, PiSelectionCandidate>();
    const selectedChunkIds = new Set<string>();
    let turns = 0;
    let toolCalls = 0;
    let cumulativeResultBytes = 0;
    let finalText = "";
    let stopReason: PiRunResult["stopReason"] = "completed";
    const timeout = setTimeout(() => {
      stopReason = "timeout";
      controller.abort();
    }, policy.timeoutMs);

    const createTool = (
      name: string,
      label: string,
      description: string,
      parameters: TSchema,
      handler: PiToolHandler,
    ): AgentTool => ({
      name,
      label,
      description,
      parameters,
      executionMode: "sequential",
      execute: async (_toolCallId, parameters_) => {
        const started = performance.now();
        try {
          const payload = await withAbort(
            handler(
              parameters_ as Readonly<Record<string, unknown>>,
              input.scope,
              controller.signal,
            ),
            controller.signal,
          );
          for (const candidate of payload.candidates ?? []) {
            for (const chunkId of candidate.chunk_ids) {
              if (!discoveredCandidates.has(chunkId)) {
                discoveredCandidates.set(chunkId, candidate);
              }
            }
          }
          for (const chunkId of payload.selectedChunkIds ?? []) {
            selectedChunkIds.add(chunkId);
          }
          const serialized = JSON.stringify(payload.data);
          const bytes = Buffer.byteLength(serialized, "utf8");
          if (
            bytes > policy.maxToolResultBytes ||
            cumulativeResultBytes + bytes > policy.maxCumulativeResultBytes
          ) {
            trace.push({
              tool: name,
              status: "blocked",
              durationMs: Math.max(0, Math.round(performance.now() - started)),
              resultCount: 0,
            });
            return {
              content: [{ type: "text", text: '{"error":"result_too_large"}' }],
              details: { status: "blocked", resultCount: 0 },
            };
          }
          cumulativeResultBytes += bytes;
          trace.push({
            tool: name,
            status: "succeeded",
            durationMs: Math.max(0, Math.round(performance.now() - started)),
            resultCount: payload.resultCount,
          });
          return {
            content: [{ type: "text", text: serialized }],
            details: { status: "succeeded", resultCount: payload.resultCount },
          };
        } catch {
          trace.push({
            tool: name,
            status: controller.signal.aborted ? "blocked" : "failed",
            durationMs: Math.max(0, Math.round(performance.now() - started)),
            resultCount: 0,
          });
          return {
            content: [{ type: "text", text: '{"error":"tool_failure"}' }],
            details: { status: "failed", resultCount: 0 },
          };
        }
      },
    });

    const tools: AgentTool[] = [
      createTool(
        "hybrid_search",
        "Hybrid search",
        "Find ranked document and chunk candidates in the authorized knowledge base.",
        searchParameters,
        this.#handlers.hybridSearch,
      ),
      createTool(
        "evidence_read",
        "Evidence reader",
        "Resolve selected chunk ids to canonical evidence and source metadata.",
        evidenceParameters,
        this.#handlers.readEvidence,
      ),
    ];
    if (input.route !== "fast" && this.#handlers.deepSearch) {
      tools.push(
        createTool(
          "deep_search",
          "Deep search",
          "Perform a bounded deeper retrieval pass when fast candidates leave an evidence gap.",
          searchParameters,
          this.#handlers.deepSearch,
        ),
      );
    }
    if (input.route !== "fast" && this.#handlers.graphSearch) {
      tools.push(
        createTool(
          "graph_search",
          "Evidence-linked graph search",
          "Find bounded one- or two-hop relationship candidates that resolve to canonical Evidence.",
          graphParameters,
          this.#handlers.graphSearch,
        ),
      );
    }
    if (input.route !== "fast" && this.#handlers.knowledgeVfs) {
      tools.push(
        createTool(
          "kb_list",
          "List canonical knowledge",
          "List a bounded logical directory inside the authorized knowledge base.",
          listParameters,
          this.#handlers.knowledgeVfs.list,
        ),
        createTool(
          "kb_find",
          "Find canonical documents",
          "Find bounded logical canonical document paths by title or source filename.",
          findParameters,
          this.#handlers.knowledgeVfs.find,
        ),
        createTool(
          "kb_grep",
          "Search canonical text",
          "Search bounded canonical node text and return logical paths with short excerpts.",
          grepParameters,
          this.#handlers.knowledgeVfs.grep,
        ),
        createTool(
          "kb_read",
          "Read canonical node",
          "Read a bounded character range from a canonical node logical path.",
          readParameters,
          this.#handlers.knowledgeVfs.read,
        ),
        createTool(
          "kb_inspect",
          "Inspect canonical metadata",
          "Inspect safe metadata for a logical knowledge path without reading its body.",
          inspectParameters,
          this.#handlers.knowledgeVfs.inspect,
        ),
      );
    }

    const context: AgentContext = {
      systemPrompt:
        "You are Uveriq's retrieval agent. Use only provided scoped tools. " +
        "Search results are candidates, not evidence. Read canonical evidence before factual claims. " +
        "Never invent citations or expose hidden reasoning.",
      messages: [],
      tools,
    };
    const prompt = {
      role: "user" as const,
      content: `Route: ${input.route}\nQuery: ${input.query}`,
      timestamp: Date.now(),
    };

    try {
      const events = agentLoop(
        [prompt],
        context,
        {
          model: this.#model,
          convertToLlm: (messages) =>
            messages.filter(
              (message): message is Message =>
                message.role === "user" ||
                message.role === "assistant" ||
                message.role === "toolResult",
            ),
          toolExecution: "sequential",
          beforeToolCall: async ({ toolCall }) => {
            if (toolCalls >= policy.maxToolCalls) {
              stopReason = "tool_budget";
              trace.push({
                tool: toolCall.name,
                status: "blocked",
                durationMs: 0,
                resultCount: 0,
              });
              return { block: true, reason: "tool_budget_exhausted" };
            }
            toolCalls += 1;
            return undefined;
          },
          shouldStopAfterTurn: ({ message }) => {
            turns += 1;
            finalText = textFrom(message) || finalText;
            if (stopReason === "tool_budget") return true;
            if (turns >= policy.maxTurns) {
              if (stopReason === "completed") stopReason = "turn_budget";
              return true;
            }
            return false;
          },
        },
        controller.signal,
        this.#streamFn,
      );
      for await (const event of events) {
        this.#captureEvent(event, (message) => {
          finalText = textFrom(message) || finalText;
        });
      }
    } catch (error) {
      if (!controller.signal.aborted) throw error;
    } finally {
      clearTimeout(timeout);
    }
    const selection = [...selectedChunkIds]
      .map((chunkId) => discoveredCandidates.get(chunkId))
      .filter((candidate): candidate is PiSelectionCandidate => candidate !== undefined);
    return {
      route: input.route,
      finalText,
      turns,
      toolCalls,
      stopReason,
      trace,
      selection,
    };
  }

  #captureEvent(event: AgentEvent, onTurn: (message: AssistantMessage) => void): void {
    if (event.type === "turn_end" && event.message.role === "assistant") {
      onTurn(event.message);
    }
  }
}
