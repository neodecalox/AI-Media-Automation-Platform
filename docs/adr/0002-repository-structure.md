# ADR 0002: Repository structure mapping

- Status: Accepted
- Date: 2026-12-26

## Context

`production.md` section 7 specifies a monorepo layout. The repository started with only `README.md`, so no migration of existing packages is required.

## Decision

Adopt the PRD layout directly:

- `apps/web` — Next.js dashboard
- `apps/api` — FastAPI control plane
- `services/orchestrator`, `services/worker-cpu`, `services/worker-gpu`, `services/worker-provider` — execution plane
- `agents/gateway` — BYOD agent and simulator
- `packages/contracts` — OpenAPI and shared schemas
- `infra/compose` — Compose files
- `migrations` — Alembic environment used by the API
- `docs/adr`, `docs/architecture`, `docs/security`, `docs/runbooks`

M0 creates the directories and the services required for a healthy development stack. GPU worker, provider worker, and the real gateway agent remain stubs or later-milestone implementations, and the UI must not present them as active product features.

## Consequences

Future milestones add behavior inside this layout instead of inventing a second structure.
