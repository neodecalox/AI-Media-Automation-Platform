# AI Media Automation Platform

Control plane for multi-tenant media workflows and BYOD Android gateways.

This repository is in **M0 bootstrap**. It is not production ready.

Primary specification: [`production.md`](production.md)

## What M0 provides

- FastAPI `/healthz`, `/readyz`, and `/api/v1/system/status`
- Next.js dashboard that shows live API status or an explicit error/empty state
- Alembic initial migration
- Development Compose topology with private PostgreSQL/Redis networking
- CI workflow for lint, test, and build

Auth, tenant isolation, uploads, jobs, and gateway enrollment are later milestones.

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

PostgreSQL and Redis are not published on host ports. They stay on the internal Compose network.

Run migrations after the API container is up:

```bash
docker compose -f infra/compose/compose.dev.yml run --rm api alembic -c /app/migrations/alembic.ini upgrade head
```

The API image workdir is `/app/apps/api`. The migrate command above uses the copied Alembic config at `/app/migrations/alembic.ini`.

## Local checks without claiming Compose health

```bash
cd apps/api
python -m pip install -e ".[dev]"
python -m ruff check src tests
python -m pytest

cd ../web
npm ci
npm run lint
npm run typecheck
npm test
npm run build
```

## Production notes

Do not deploy from a source checkout. Staging and production must use tested images, private database/Redis, HTTPS, and owner-approved infrastructure. See `docs/implementation-plan.md` and `docs/m0-status.md`.

Never commit `.env`, provider keys, Tailscale auth keys, or customer media.
