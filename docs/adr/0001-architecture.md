# ADR 0001: Architecture baseline for M0

- Status: Accepted for bootstrap
- Date: 2026-12-26
- Spec: `production.md`

## Context

The product is a multi-tenant SaaS control plane with BYOD Android gateways, asynchronous media jobs, and later product modules. The repository started empty. Default stack choices in the PRD are proposals, not owner-confirmed infrastructure.

## Decision

1. **Modular monolith for the MVP control plane.** FastAPI owns HTTP, tenancy, jobs, and audit. Next.js is the dashboard. Workers and the gateway agent are separate processes, not separate product databases.
2. **PostgreSQL is the source of truth.** Redis/Celery are execution and notification mechanisms only. Billing and final job state will not live in Redis.
3. **Object storage holds media bytes.** The database stores metadata, hashes, ownership, and object keys. Local development uses an S3-compatible service.
4. **API version prefix is `/api/v1`.** Health endpoints stay unversioned: `/healthz` and `/readyz`.
5. **Tenant isolation is application-enforced from M1**, with PostgreSQL RLS as defense-in-depth when tables exist. M0 does not yet expose tenant resources.
6. **Gateway agents are outbound-only.** ADB stays on the local host/LAN. No public ADB, Docker socket, or customer remote shell.
7. **Provider integrations sit behind adapters.** M0 defines the adapter interface location only; no vendor is claimed as available.
8. **Docker Compose is the local and MVP deployment unit.** Development may publish web/API on localhost. Database and Redis stay on an internal Compose network.
9. **Caddy is the default reverse proxy** for staging/production. Development may call web/API directly on localhost.
10. **Auth will use a mature library or OIDC provider in M1.** M0 does not invent cryptography or a custom password hasher.
11. **Times are stored in UTC.** The UI will render the user timezone later.
12. **No fabricated operational data.** Empty, loading, and error states are required. Demo metrics must not appear as live telemetry.

## Pinned bootstrap versions

Chosen on 2026-12-26 from current stable releases that match the local toolchain:

| Component | Pin | Rationale |
|---|---|---|
| Python | 3.12 | Installed on the audit host; widely supported by FastAPI/Celery |
| Node.js | 22.24.0 | Installed locally; Next.js 16 requires Node >= 20.9 |
| Next.js | 16.5.3 | Current stable |
| React | 19.3.1 | Current stable paired with Next.js 16 |
| FastAPI | 0.168.5 | Current stable |
| SQLAlchemy | 2.1.10 | Current 2.1 series |
| PostgreSQL image | `postgres:16.16-alpine` | Conservative supported major; 19.0 is newly released |
| Redis image | `redis:7.4.12-alpine` | Conservative Celery-compatible pin; Redis 8 exists but is not required for M0 |
| Python base image | `python:3.12-slim-bookworm` | Minimal runtime |
| Node base image | `node:22.24.0-bookworm-slim` | Matches local Node |

Lockfiles are committed after install. Image digests should be recorded in CI once images are built.

## Consequences

- M0 can prove health, readiness, migrations, and a real dashboard without implementing auth or jobs.
- M1 cannot start until M0 lint/test/build and documented quickstart are green, or remaining M0 blockers are explicit.
- Production deployment remains blocked on owner decisions listed in `docs/implementation-plan.md`.

## Uncertainties requiring owner confirmation

- Cloud host, region, domain, DNS, and budget
- Whether the GitHub repository should be made private, as the PRD requires
- Tailscale tailnet and operator versus customer topology
- Gateway OS and real Android device access
- Identity provider, object-storage backend, GPU availability, and provider credentials
- Quota, retention, and compliance review before public commercial launch
