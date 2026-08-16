import { createHash, timingSafeEqual } from "node:crypto";

import { fingerprintToken } from "./logging.js";

export type PrincipalRole = "admin" | "member" | "viewer";

export interface ApiPrincipal {
  readonly subject: string;
  readonly tenantId: string;
  readonly roles: readonly PrincipalRole[];
  readonly tokenFingerprint?: string;
}

export interface ApiAuthenticator {
  authenticate(authorization: string | undefined): ApiPrincipal | undefined;
}

export type AuthorizedAction =
  | "kb.list"
  | "kb.create"
  | "document.list"
  | "document.upload"
  | "job.read"
  | "source.read"
  | "search"
  | "projection.read"
  | "capabilities.read";

const READER_ACTIONS = new Set<AuthorizedAction>([
  "kb.list",
  "document.list",
  "job.read",
  "source.read",
  "search",
  "projection.read",
  "capabilities.read",
]);

export function canPerform(principal: ApiPrincipal, action: AuthorizedAction): boolean {
  if (principal.roles.includes("admin")) return true;
  if (principal.roles.includes("member")) return true;
  if (principal.roles.includes("viewer")) return READER_ACTIONS.has(action);
  return false;
}

function digest(value: string): Buffer {
  return createHash("sha256").update(value, "utf8").digest();
}

export class StaticBearerAuthenticator implements ApiAuthenticator {
  readonly #expectedDigest: Buffer;

  constructor(token: string, private readonly tenantId: string, private readonly subject = "workspace") {
    if (!token || !tenantId) throw new Error("Authentication configuration is incomplete.");
    this.#expectedDigest = digest(token);
  }

  authenticate(authorization: string | undefined): ApiPrincipal | undefined {
    if (!authorization?.startsWith("Bearer ")) return undefined;
    const candidate = authorization.slice("Bearer ".length);
    if (!candidate || !timingSafeEqual(digest(candidate), this.#expectedDigest)) return undefined;
    return {
      subject: this.subject,
      tenantId: this.tenantId,
      roles: ["admin"],
      tokenFingerprint: fingerprintToken(candidate),
    };
  }
}
