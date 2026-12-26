# Implementation plan

Primary specification: `production.md`
Current milestone: **M3 — BYOD / Phone Bank** (M0, M1, and M2 gates passed on 2026-12-26)
Production readiness: **not claimed**

This plan maps PRD milestones to FR/AC identifiers. A milestone is complete only after its exit tests pass. Later milestones stay blocked until the previous gate is accepted.

## Gate rule

Do not start the next milestone until the current milestone exit criteria pass, except for documentation of known blockers. Real-device, Tailscale, staging, and restore tests cannot be marked passed without evidence.

## M0 — Architecture and bootstrap

Exit: fresh clone quickstart works; lint/test/build green.

| ID | Task | Maps to | Depends on | Status |
|---|---|---|---|---|
| P0-001 | Audit repository, ADRs, version pins, lockfiles | PRD §7, §20 | none | Done |
| P0-002 | Scaffold web/API/contracts, Compose dev, `/healthz`, `/readyz`, initial migration | AC-01 (partial), first deliverable | P0-001 | Done; Compose health proven in CI |
| P0-003 | Secrets/env conventions, private Compose network, baseline security | PRD §8, §13 | P0-002 | Done |
| P0-004 | GitHub conventions, local issue backlog, CI checks | PRD §16 | P0-002 | Done; CI green on `643dff6` |

M0 does **not** implement auth, tenant isolation, uploads, jobs, or gateway enrollment. Those belong to M1–M3.

## M1 — SaaS core

Exit: AC-02, AC-03, AC-04, AC-06 pass.

| ID | Task | Maps to | Depends on |
|---|---|---|---|
| P0-005 | Identity/auth, tenant memberships, RBAC | FR-CORE-01, AC-02, AC-03 | M0 | Done; AC-02/AC-03 passed locally and in CI |
| P0-006 | Migrations, signed upload/download, object validation | FR-MEDIA-01, AC-04, AC-06 | P0-005 | Done; AC-04/AC-06 passed locally and in CI |
| P0-007 | Audit, usage ledger, entitlements | FR-CORE-02, AC-24 | P0-005 | Done for M1 usage/audit reads |
| P0-008 | Dashboard shell and project list | PRD §12 | P0-005 | Done; browser flow verified locally |

## M2 — Orchestration

Exit: AC-05, AC-07, AC-08, AC-09 pass.

| ID | Task | Maps to | Depends on |
|---|---|---|---|
| P0-009 | Job state machine, outbox, dispatcher, lease/fencing | FR-JOB-01, AC-07 | M1 | Done; AC-07 passed locally and in CI |
| P0-010 | CPU worker and real FFmpeg trim/render | FR-CLIP-01 P0 spike, AC-05 | P0-009, P0-006 | Done; AC-05 passed locally and in CI |
| P0-011 | Workflow templates and job timeline UI | FR-JOB-01, PRD §12 | P0-009 | Done |
| P0-012 | Cancellation, retry, usage deduplication | AC-08, AC-09 | P0-009 | Done; AC-08/AC-09 passed locally and in CI |

## M3 — BYOD / Phone Bank

Exit: AC-11 through AC-20 for the real pilot scope; no public ADB.

| ID | Task | Maps to | Depends on |
|---|---|---|---|
| P0-013 | Agent enrollment, credential rotation, gateway simulator | FR-DEVICE-01, AC-17, AC-20 | M2 | Implemented; AC-17/AC-20 passed locally and in CI |
| P0-014 | Agent runtime, heartbeat, inventory, local ADB detection | FR-DEVICE-02, FR-GATEWAY-01 | P0-013 | Implemented; local ADB detection returns an empty list when no device is attached |
| P0-015 | Claim API, allowlisted diagnostic actions, result integration | FR-GATEWAY-01, AC-14, AC-18 | P0-014 | Implemented; AC-18 passed locally and in CI. AC-14 real-device result remains blocked |
| P0-016 | Device Manager UI, revoke, error handling | PRD §12, AC-16 | P0-015 | Implemented; browser flow verified locally. Real revoke/network AC-16 remains blocked |
| P0-017 | Tailscale policy and networks A/B with real Android | AC-11, AC-12, AC-13 | Owner tailnet + devices | Blocked on owner devices/networks |
| P0-018 | Offline/reconnect and adversarial boundary tests | AC-15, AC-19 | P0-017 | Simulator lease/expiry tests passed locally and in CI; real network tests blocked |

Real Android and multi-network tests stay **blocked** until the owner provides authorized devices and distinct networks. Simulator tests do not replace AC-11–AC-19.

## M4 — Production pilot

Exit: AC-21 through AC-26.

| ID | Task | Maps to | Depends on |
|---|---|---|---|
| P0-019 | GHCR images, CI/CD, staging, deployment approvals | AC-10, AC-21 | M3, owner registry/host |
| P0-020 | Monitoring, backups, restore drill, incident runbooks | AC-22, AC-23 | P0-019 |
| P0-021 | Pilot security/load/accessibility review | AC-24, AC-25, AC-26 | P0-020 |

## M5 / M6

P1 modules (AutoClip product workflow, Winning Product Ads, News video) start only after P0 gates. P2/P3 remain backlog. Provider adapters stay interfaces until official docs, credentials, and tested capability exist.

## Dependency sketch

```
M0 bootstrap
  -> M1 auth/tenancy/assets
    -> M2 jobs + FFmpeg slice
      -> M3 gateway simulator, then real BYOD
        -> M4 staging/ops
          -> M5 P1 modules
```

## Owner questions required before later phases

1. Make the GitHub repository private, matching the PRD?
2. Cloud host, region, domain, DNS, and budget?
3. Tailscale account/tailnet and whether customer gateways join the tailnet or use public authenticated HTTPS/WSS?
4. First gateway OS (Windows/Linux/macOS) and authorized Android devices?
5. Identity provider choice for M1?
6. Object-storage backend for staging/production?
7. GPU worker availability and any provider credentials? None are assumed.

## Current blockers

M0 Compose health is proven in CI. See `docs/m0-status.md`. M1 gate passed on commit `c63622a`. See `docs/m1-status.md`. M2 gate passed on commit `3d241e0`. See `docs/m2-status.md`. M3 simulator acceptance passed in CI on commit `2596299`. See `docs/m3-status.md`. Real Android and multi-network tests remain blocked until the owner provides authorized devices and distinct networks. Do not start M4.
