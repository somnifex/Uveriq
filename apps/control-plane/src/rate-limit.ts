export interface RateLimitConfig {
  readonly capacity: number;
  readonly refillPerSecond: number;
}

export interface RateLimitDecision {
  readonly allowed: boolean;
  readonly retryAfterMs: number;
  readonly remaining: number;
}

interface Bucket {
  tokens: number;
  updatedAt: number;
}

export class TokenBucketRateLimiter {
  readonly #buckets = new Map<string, Bucket>();
  readonly #config: RateLimitConfig;
  readonly #now: () => number;

  constructor(config: RateLimitConfig, now: () => number = () => Date.now()) {
    if (config.capacity < 1) throw new Error("Rate limit capacity must be positive.");
    if (config.refillPerSecond <= 0) throw new Error("Refill rate must be positive.");
    this.#config = config;
    this.#now = now;
  }

  consume(key: string, cost = 1): RateLimitDecision {
    const now = this.#now();
    const bucket = this.#buckets.get(key);
    if (!bucket) {
      const tokens = Math.max(0, this.#config.capacity - cost);
      this.#buckets.set(key, { tokens, updatedAt: now });
      if (cost > this.#config.capacity) {
        return { allowed: false, retryAfterMs: retryDelay(cost, this.#config), remaining: 0 };
      }
      return { allowed: true, retryAfterMs: 0, remaining: Math.floor(tokens) };
    }
    const elapsedSeconds = Math.max(0, (now - bucket.updatedAt) / 1000);
    const refilled = Math.min(
      this.#config.capacity,
      bucket.tokens + elapsedSeconds * this.#config.refillPerSecond,
    );
    if (refilled < cost) {
      bucket.tokens = refilled;
      bucket.updatedAt = now;
      return {
        allowed: false,
        retryAfterMs: retryDelay(cost - refilled, this.#config),
        remaining: Math.floor(refilled),
      };
    }
    bucket.tokens = refilled - cost;
    bucket.updatedAt = now;
    return { allowed: true, retryAfterMs: 0, remaining: Math.floor(bucket.tokens) };
  }

  reset(key: string): void {
    this.#buckets.delete(key);
  }
}

function retryDelay(deficit: number, config: RateLimitConfig): number {
  return Math.ceil((deficit / config.refillPerSecond) * 1000);
}
