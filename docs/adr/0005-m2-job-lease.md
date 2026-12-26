# ADR 0005: Database leases for M2 job dispatch

- Status: Accepted for M2
- Date: 2026-12-26

## Context

The PRD requires PostgreSQL as the source of truth for job state, Redis/Celery as execution/notification, and at most one active lease per job. Local development on this VM uses a native Windows stack, and Celery worker pools are a poor fit for that environment.

## Decision

- Job submit writes the job row and an outbox event in one transaction.
- Workers claim jobs through authenticated internal API routes. Claim uses `SELECT ... FOR UPDATE SKIP LOCKED` and a fencing token.
- Redis stores dispatch notifications published from the outbox. Redis is not the billing or final-status store.
- The CPU worker downloads and uploads media through worker-authenticated API routes, then runs FFmpeg with a fixed argument list.
- Celery is deferred until a Linux worker runtime is the default execution environment. The lease and fencing contract stays the same if Celery later wraps the claim loop.

## Consequences

M2 acceptance tests can exercise claim, fencing, retry, and cancellation without a Celery process. Compose still runs orchestrator and worker-cpu as separate services.
