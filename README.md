# AI Media Automation Platform

Control plane for multi-tenant media workflows and BYOD Android gateways.

This repository is in **M3 BYOD / Phone Bank**. It is not production ready.

Primary specification: [`production.md`](production.md)

## What M1 provides

- Local email/password identity, organizations, memberships, and RBAC
- Tenant-scoped projects, signed asset upload/download, and media validation
- Audit events, usage ledger, and media quotas
- Next.js dashboard for sign-in, organization switching, projects, assets, and usage
- FastAPI `/healthz`, `/readyz`, and `/api/v1/system/status`
- Job submit, lease/fencing, CPU worker claim, and real FFmpeg trim/render
- Job timeline, cooperative cancellation, and usage ledger entries for completed renders

Gateway enrollment, simulator diagnostics, and Device Manager are M3. Real Android and multi-network tests stay blocked until the owner provides devices and networks.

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
# AMAP_INTEGRATION=1 python -m pytest tests/test_m1_acceptance.py tests/test_m2_acceptance.py

cd ../web
npm ci
npm run lint
npm run typecheck
npm test
npm run build
```

Native API startup needs `AMAP_AUTH_SECRET` and `AMAP_WORKER_TOKEN` of at least 32 characters, a migrated database, and `ffprobe`/`ffmpeg` on `PATH`. Start `services/worker-cpu/main.py` so queued trim jobs can run.

## Production notes

Do not deploy from a source checkout. Staging and production must use tested images, private database/Redis, HTTPS, and owner-approved infrastructure. See `docs/implementation-plan.md`, `docs/m0-status.md`, `docs/m1-status.md`, `docs/m2-status.md`, and `docs/m3-status.md` when present.

Never commit `.env`, provider keys, Tailscale auth keys, or customer media.
