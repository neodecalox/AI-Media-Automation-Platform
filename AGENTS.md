# Agent instructions

Read `production.md` first. It is the product specification and implementation contract.

## Rules

- Implement milestones in order. Do not start the next milestone until the current exit tests pass.
- Do not present mock metrics, fake device counts, or placeholder media as live results.
- Do not commit secrets, customer media, Tailscale keys, or provider tokens.
- Tenant-owned queries must be tenant-scoped once M1 lands. Never trust `tenant_id` from the request body alone.
- Gateway tasks are allowlisted. No arbitrary shell, APK install, credential extraction, or public ADB.
- If a check fails, fix the cause and rerun. Do not skip or silence failing tests to report success.
- Update `docs/implementation-plan.md` and `docs/m0-status.md` (or the current milestone status file) with evidence.

## Current milestone

M0, M1, and M2 passed. Current work is M3 — BYOD / Phone Bank. See `docs/implementation-plan.md`, `docs/m2-status.md`, and `docs/m3-status.md` once M3 work starts.
