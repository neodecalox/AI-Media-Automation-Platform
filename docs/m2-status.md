# M2 status

Updated: 2026-12-26 15:40 Asia/Tomsk (UTC+7)
Milestone: M2 — Orchestration
Production readiness: not claimed
Gate: **local acceptance passed; CI pending after push**

## Scope

- P0-009 job state machine, outbox, dispatcher, lease/fencing
- P0-010 CPU worker and real FFmpeg trim/render
- P0-011 workflow templates and job timeline UI
- P0-012 cancellation, retry, usage deduplication

Exit requires AC-05, AC-07, AC-08, and AC-09.

## Local evidence

```text
python -m alembic -c migrations/alembic.ini upgrade head
# 0003_m2_orchestration

python -m ruff check src tests
# All checks passed

python -m pytest
# 4 passed, 10 skipped without AMAP_INTEGRATION

AMAP_INTEGRATION=1 python -m pytest tests/test_ready_integration.py tests/test_m1_acceptance.py tests/test_m2_acceptance.py
# 10 passed
# AC-05 real FFmpeg trim/render succeeded
# AC-07 idempotency and single active lease passed
# AC-08 lease recovery without duplicate usage passed
# AC-09 queued cancel and cooperative running cancel passed

npm run lint && npm run typecheck && npm test && npm run build
# lint/typecheck/test/build succeeded
```

Live native stack:

- API submitted a trim job; worker claimed it and FFmpeg produced a real output; job reached `SUCCEEDED`
- Browser: register, upload MP4, submit trim/render, observe QUEUED → RUNNING → SUCCEEDED, timeline events, signed preview link, usage `job_render: 1`, English/dark, 390px layout, logout redirect
- Source dropdown lists uploaded `source.mp4` and excludes job output files

## Decisions

- PostgreSQL leases and fencing tokens are the source of truth. See `docs/adr/0005-m2-job-lease.md`.
- Platform workers authenticate with `AMAP_WORKER_TOKEN`, separate from human sessions and agent credentials.
- Workflow/clip entitlements are enabled for new organizations so the P0 trim spike can run.

## Limitations

- Celery is not used in M2; Redis only carries outbox notifications.
- Docker Engine is unavailable on this VM, so Compose `up` is left to CI.
- Gateway enrollment remains M3.
- Production readiness is not claimed.

## Next action

Push M2, wait for CI, then record the gate. Do not start M3 until AC-05, AC-07, AC-08, and AC-09 are green in CI.
