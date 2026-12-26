# M1 status

Updated: 2026-12-26 15:30 Asia/Tomsk (UTC+7)
Milestone: M1 — SaaS core
Production readiness: not claimed
Gate: **local acceptance passed; CI pending after push**

## Scope

- P0-005 identity, tenants, memberships, RBAC
- P0-006 signed upload/download and object validation
- P0-007 audit, usage ledger, entitlements
- P0-008 dashboard shell and project list

Exit requires AC-02, AC-03, AC-04, and AC-06.

## Local evidence

```text
python -m alembic -c migrations/alembic.ini upgrade head
# 0002_m1_saas_core

python -m ruff check src tests
# All checks passed

python -m pytest
# 4 passed, 5 skipped without AMAP_INTEGRATION

AMAP_INTEGRATION=1 python -m pytest tests/test_ready_integration.py tests/test_m1_acceptance.py
# readiness passed
# AC-02, AC-03, AC-04, AC-06 passed

npm run lint && npm run typecheck && npm test && npm run build
# lint/typecheck/test/build succeeded; 3 Vitest tests passed
```

Browser verification on the native stack:

- Unauthenticated `/`, `/projects`, `/assets`, `/usage`, and `/organization` redirected to login
- Register, create organization, create project, upload original MP4, signed download, and usage ledger all worked against the live API
- Upload without rights confirmation showed the API error
- English/dark toggles and 390px layout remained usable
- Sign-out revoked the session and protected routes redirected to login

## Decisions

- Local email/password identity until the owner chooses an OIDC provider. See `docs/adr/0004-local-identity.md`.
- Tenant isolation uses authenticated `X-Organization-Id` plus PostgreSQL RLS.
- Native local storage uses HMAC signed URLs. Compose development uses S3-compatible signed URLs.

## Limitations

- No owner-selected identity provider, mail delivery, or production secret manager.
- Invitation and password-reset tokens are returned only in local/test.
- Gateway enrollment remains M3. M1 only separates agent credentials from human sessions.
- Docker Engine is unavailable on this VM, so Compose `up` was not re-run locally.
- M2 has not started.

## Next action

Push M1, wait for CI, then record the gate. Do not start M2 until CI and the M1 exit criteria are green.
