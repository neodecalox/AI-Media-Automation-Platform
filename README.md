# AI Media Automation Platform

Control plane for multi-tenant media workflows and BYOD Android gateways.

This repository has passed **M1 SaaS core**. It is not production ready.

Primary specification: [`production.md`](production.md)

## What M1 provides

- Local email/password identity, organizations, memberships, and RBAC
- Tenant-scoped projects, signed asset upload/download, and media validation
- Audit events, usage ledger, and media quotas
- Next.js dashboard for sign-in, organization switching, projects, assets, and usage
- FastAPI `/healthz`, `/readyz`, and `/api/v1/system/status`

M1 gate passed. Jobs, FFmpeg orchestration, and gateway enrollment remain later milestones until their own acceptance tests pass.

## Local quickstart (Docker Compose)

Prerequisites: Docker Engine and Compose v2.

```bash
cp .env.example .env
docker compose -f infra/compose/compose.dev.yml --env-file .env up --build
```

Then open:

- Dashboard: http://localhost:3000
- API liveness: http://localhost:8000/healthz
- API readiness: http://localhost:8000/readyz

PostgreSQL and Redis are not published on host ports. Development Compose publishes object storage on `127.0.0.1:9000` so browsers can use signed URLs. The bucket stays private.

The API container runs `alembic upgrade head` on startup.

## Native local checks

```bash
cd apps/api
python -m pip install -e ".[dev]"
python -m ruff check src tests
python -m pytest

# After PostgreSQL is migrated:
# AMAP_INTEGRATION=1 python -m pytest tests/test_m1_acceptance.py

cd ../web
npm ci
npm run lint
npm run typecheck
npm test
npm run build
```

Native API startup needs `AMAP_AUTH_SECRET` of at least 32 characters, a migrated database, and `ffprobe` on `PATH` for video validation.

## Production notes

Do not deploy from a source checkout. Staging and production must use tested images, private database/Redis, HTTPS, and owner-approved infrastructure. See `docs/implementation-plan.md`, `docs/m0-status.md`, and `docs/m1-status.md`.

Never commit `.env`, provider keys, Tailscale auth keys, or customer media.
