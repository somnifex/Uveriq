import type {
  CreateKnowledgeBaseRequest,
  KnowledgeBaseItem,
} from "@uveriq/contracts";

export interface KnowledgeBaseRepository {
  list(tenantId: string): Promise<readonly KnowledgeBaseItem[]>;
  create(
    tenantId: string,
    input: CreateKnowledgeBaseRequest,
  ): Promise<{ readonly item: KnowledgeBaseItem; readonly created: boolean }>;
}

export class KnowledgeBaseConflictError extends Error {}

export class KnowledgeBaseInputError extends Error {}

export class KnowledgeBaseService {
  constructor(private readonly repository: KnowledgeBaseRepository) {}

  list(tenantId: string): Promise<readonly KnowledgeBaseItem[]> {
    return this.repository.list(tenantId);
  }

  create(
    tenantId: string,
    input: CreateKnowledgeBaseRequest,
  ): Promise<{ readonly item: KnowledgeBaseItem; readonly created: boolean }> {
    const slug = input.slug.trim();
    const name = input.name.trim();
    if (!/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(slug)) {
      throw new KnowledgeBaseInputError(
        "Slug must use lowercase letters, numbers, and single hyphens.",
      );
    }
    if (!name || name.length > 200) {
      throw new KnowledgeBaseInputError("Name must contain between 1 and 200 characters.");
    }
    return this.repository.create(tenantId, { slug, name });
  }
}
