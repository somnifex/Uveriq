import assert from "node:assert/strict";
import test from "node:test";

import { TokenBucketRateLimiter } from "../src/rate-limit.js";

test("rate limiter allows requests up to capacity then rejects with retry-after", () => {
  const now = 0;
  const limiter = new TokenBucketRateLimiter(
    { capacity: 3, refillPerSecond: 1 },
    () => now,
  );
  const key = "subject-1";
  assert.equal(limiter.consume(key).allowed, true);
  assert.equal(limiter.consume(key).allowed, true);
  assert.equal(limiter.consume(key).allowed, true);
  const denied = limiter.consume(key);
  assert.equal(denied.allowed, false);
  assert.ok(denied.retryAfterMs > 0);
});

test("rate limiter refills tokens over wall time", () => {
  let now = 0;
  const limiter = new TokenBucketRateLimiter(
    { capacity: 2, refillPerSecond: 2 },
    () => now,
  );
  const key = "subject-2";
  assert.equal(limiter.consume(key).allowed, true);
  assert.equal(limiter.consume(key).allowed, true);
  assert.equal(limiter.consume(key).allowed, false);
  now = 1000;
  assert.equal(limiter.consume(key).allowed, true);
});

test("rate limiter isolates subjects", () => {
  const now = 0;
  const limiter = new TokenBucketRateLimiter(
    { capacity: 1, refillPerSecond: 1 },
    () => now,
  );
  assert.equal(limiter.consume("a").allowed, true);
  assert.equal(limiter.consume("a").allowed, false);
  assert.equal(limiter.consume("b").allowed, true);
});

test("rate limiter reports remaining budget", () => {
  const now = 0;
  const limiter = new TokenBucketRateLimiter(
    { capacity: 5, refillPerSecond: 1 },
    () => now,
  );
  const first = limiter.consume("c");
  assert.equal(first.allowed, true);
  assert.equal(first.remaining, 4);
});
