---
name: performance-and-concurrency
description: Performance and concurrency. Use when something is slow or uses too much memory, when scaling or caching is discussed, or when code uses threads, async/await, goroutines, workers, queues, locks, shared state, retries or timeouts, including race conditions and deadlocks.
---

# Performance and Concurrency

## Performance: measure first

1. State the goal as a number ("95 % of requests under 300 ms with 100 users").
2. Reproduce with realistic data volume and measure.
3. Profile to find where the time or memory actually goes.
4. Change one thing, measure again, keep it only if it helps.

Usual causes, in order of payoff: wrong algorithm or data structure; I/O inside a
loop (N+1); no index; work repeated that could be done once; unbounded memory.
A cache adds an invalidation problem – state what may be stale and for how long.

## Concurrency

- Prefer no shared mutable state: immutable values, message passing, one owner per
  piece of data.
- If state is shared, guard **every** access with the same mechanism. Check-then-act
  and read-modify-write must be atomic.
- Acquire multiple locks in one fixed order; don't hold a lock across I/O or
  `await`.
- Bound everything: pool sizes, queue lengths, parallel requests.
- In async code don't block the event loop, and never drop a task or promise
  without handling its errors.

## Remote calls

Every call gets a timeout. Retry only what is safe to repeat (idempotent), with
exponential backoff, jitter and a limit. Assume a message can arrive twice.

## Testing

A test that passes once proves little about a race. Make interleavings
controllable (inject the clock or scheduler), use the platform's detectors
(`go test -race`, ThreadSanitizer) and stress the critical section. Never fix a
flaky test with a longer sleep.
