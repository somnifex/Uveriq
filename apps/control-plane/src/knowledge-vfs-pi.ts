import {
  KnowledgeVfs,
  KnowledgeVfsError,
  type KnowledgeVfsScope,
} from "./knowledge-vfs.js";
import type {
  PiKnowledgeVfsTools,
  PiSelectionCandidate,
  PiToolPayload,
} from "./pi-runtime.js";

function candidateFromMatch(match: {
  documentId: string;
  documentVersionId: string;
  title: string;
  chunkIds: readonly string[];
  snippet: string;
}): PiSelectionCandidate {
  return {
    document_id: match.documentId,
    document_version_id: match.documentVersionId,
    title: match.title,
    score: 1,
    chunk_ids: match.chunkIds,
    snippet: match.snippet,
  };
}

function stringArgument(
  arguments_: Readonly<Record<string, unknown>>,
  name: string,
  required: true,
): string;
function stringArgument(
  arguments_: Readonly<Record<string, unknown>>,
  name: string,
  required?: false,
): string | undefined;
function stringArgument(
  arguments_: Readonly<Record<string, unknown>>,
  name: string,
  required = false,
): string | undefined {
  const value = arguments_[name];
  if (typeof value === "string") return value;
  if (!required && value === undefined) return undefined;
  throw new KnowledgeVfsError("invalid_request", `${name} must be a string.`);
}

function numberArgument(
  arguments_: Readonly<Record<string, unknown>>,
  name: string,
): number | undefined {
  const value = arguments_[name];
  if (typeof value === "number") return value;
  if (value === undefined) return undefined;
  throw new KnowledgeVfsError("invalid_request", `${name} must be a number.`);
}

function vfsScope(scope: KnowledgeVfsScope): KnowledgeVfsScope {
  return { tenantId: scope.tenantId, knowledgeBaseId: scope.knowledgeBaseId };
}

export function createKnowledgeVfsPiTools(vfs: KnowledgeVfs): PiKnowledgeVfsTools {
  return {
    list: async (arguments_, scope): Promise<PiToolPayload> => {
      const path = stringArgument(arguments_, "path");
      const limit = numberArgument(arguments_, "limit");
      const result = await vfs.list(vfsScope(scope), {
        ...(path === undefined ? {} : { path }),
        ...(limit === undefined ? {} : { limit }),
      });
      return { data: result, resultCount: result.entries.length };
    },
    find: async (arguments_, scope): Promise<PiToolPayload> => {
      const limit = numberArgument(arguments_, "limit");
      const result = await vfs.find(vfsScope(scope), {
        query: stringArgument(arguments_, "query", true),
        ...(limit === undefined ? {} : { limit }),
      });
      return { data: result, resultCount: result.entries.length };
    },
    grep: async (arguments_, scope): Promise<PiToolPayload> => {
      const limit = numberArgument(arguments_, "limit");
      const snippetChars = numberArgument(arguments_, "snippet_chars");
      const result = await vfs.grep(vfsScope(scope), {
        query: stringArgument(arguments_, "query", true),
        ...(limit === undefined ? {} : { limit }),
        ...(snippetChars === undefined ? {} : { snippetChars }),
      });
      return {
        data: result,
        resultCount: result.matches.length,
        candidates: result.matches.map(candidateFromMatch),
      };
    },
    read: async (arguments_, scope): Promise<PiToolPayload> => {
      const offset = numberArgument(arguments_, "offset");
      const maxChars = numberArgument(arguments_, "max_chars");
      const result = await vfs.read(vfsScope(scope), {
        path: stringArgument(arguments_, "path", true),
        ...(offset === undefined ? {} : { offset }),
        ...(maxChars === undefined ? {} : { maxChars }),
      });
      return {
        data: result,
        resultCount: 1,
        candidates: [
          {
            document_id: result.documentId,
            document_version_id: result.documentVersionId,
            title: result.title,
            score: 1,
            chunk_ids: result.chunkIds,
            snippet: result.content,
          },
        ],
      };
    },
    inspect: async (arguments_, scope): Promise<PiToolPayload> => {
      const result = await vfs.inspect(vfsScope(scope), {
        path: stringArgument(arguments_, "path", true),
      });
      return { data: result, resultCount: 1 };
    },
  };
}
