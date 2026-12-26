# M0 status

Updated: 2026-12-26 15:18 Asia/Tomsk (UTC+7)
Milestone: M0 — Architecture and bootstrap
Production readiness: not claimed
Gate: **passed**

## Exit criteria

| Criterion | Result |
|---|---|
| Fresh clone quickstart documented | Done in `README.md` |
| Lint green | API `ruff check` passed; web `eslint` passed |
| Unit tests green | API 4 passed, 1 skipped without integration flag; web 3 passed; worker-cpu 2 passed |
| Build green | `next build` succeeded |
| Compose config valid | `docker-compose config` succeeded |
| Compose stack healthy | GitHub Actions `compose` job succeeded on commit `643dff6`. `/healthz` returned `{"status":"ok","service":"api"}`. `/readyz` returned `{"status":"ready","checks":{"database":"ok","redis":"ok"}}`. Dashboard `http://127.0.0.1:3000` returned success. |

## Commands and results

```text
python -m ruff check src tests
# All checks passed!

python -m pytest
# 4 passed, 1 skipped, even when live DATABASE/REDIS URLs are present in the shell

AMAP_INTEGRATION=1 ... python -m pytest tests/test_ready_integration.py
# 1 passed against local PostgreSQL 16 and Memurai/Redis

python -m alembic -c migrations/alembic.ini upgrade head
# Running upgrade -> 0001_m0_bootstrap
# platform_bootstrap row: 1 | m0

npm run lint && npm run typecheck && npm test && npm run build
# lint/typecheck/test/build succeeded; 3 Vitest tests passed

docker-compose -f infra/compose/compose.dev.yml config
# rendered successfully

GET /healthz -> 200 {"status":"ok","service":"api"}
GET /readyz -> 200 {"status":"ready","checks":{"database":"ok","redis":"ok"}}
GET /api/v1/system/status -> 200, production_ready=false, no fabricated inventory
GET http://localhost:3000 -> 200
```

CI evidence:

- Run: https://github.com/neodecalox/AI-Media-Automation-Platform/actions/runs/51920448857
- Jobs `api`, `web`, and `compose` succeeded for push and pull_request
- First compose run failed because Alembic resolved `script_location` from the API workdir; fixed with `%(here)s`

Browser verification on the native stack:

- Overview showed live API status, not sample gateway/device/job counts
- Indonesian/English and light/dark toggles worked
- Projects, Device Manager, and Jobs showed honest empty states
- Mobile 390px layout stacked navigation and remained usable

## Limitations

- M0 is a bootstrap. Auth, tenancy, uploads, jobs, and real gateways are not implemented.
- Local verification used native PostgreSQL and Redis because Docker Engine is unavailable until reboot. Compose health was proven in GitHub Actions.
- Official MinIO community images are no longer anonymously pullable; development Compose uses `pgsty/silo`.
- GitHub Issues/Projects were not created. A local manifest is in `docs/backlog/github-issues.md`.
- The GitHub repository is currently public; the PRD requires private.

## Blockers

Owner decisions remain open: repo visibility, cloud host, Tailscale, identity provider, storage backend, gateway OS/devices. These do not block M1 local implementation.

## Next action

M1 — SaaS core: identity, tenant isolation, assets, audit, usage, and dashboard shell. Exit requires AC-02, AC-03, AC-04, and AC-06.
