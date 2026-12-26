# M3 status

Updated: 2026-12-26 15:55 Asia/Tomsk (UTC+7)
Milestone: M3 — BYOD / Phone Bank
Production readiness: not claimed
Gate: **simulator acceptance passed locally and in CI; real-device and multi-network criteria blocked**

## Scope

- P0-013 agent enrollment, credential rotation, gateway simulator
- P0-014 agent runtime, heartbeat, inventory, local ADB detection
- P0-015 claim API, allowlisted diagnostic action, result integration
- P0-016 Device Manager UI, revoke, error handling
- P0-017 Tailscale policy and networks A/B with real Android
- P0-018 offline/reconnect and adversarial boundary tests

Exit requires AC-11 through AC-20 for the real pilot scope. Simulator tests do not replace AC-11 through AC-19.

## Local evidence

```text
python -m alembic -c migrations/alembic.ini upgrade head
# 0004_m3_byod

python -m ruff check src tests
# All checks passed

python -m pytest
# 4 passed, 14 skipped without AMAP_INTEGRATION

AMAP_INTEGRATION=1 python -m pytest tests/test_ready_integration.py tests/test_m1_acceptance.py tests/test_m2_acceptance.py tests/test_m3_acceptance.py
# 14 passed
# AC-17 expired/reused enrollment and cross-tenant IDs denied
# AC-18 non-allowlisted task, unsafe parameters, unauthorized device, expired lease rejected
# AC-20 simulator enroll, heartbeat, inventory, claim, and observed get_health succeeded

python -m pytest agents/gateway/test_runtime.py
# 3 passed

npm run lint && npm run typecheck && npm test && npm run build
# lint/typecheck/test/build succeeded
```

Live native stack:

- API enrolled a simulator gateway, accepted inventory, and completed `device.get_health` with `source=simulator`
- Browser: empty Device Manager, one-time enrollment token, enrolled gateway `browser-gateway · online`, simulator device labeled as not a real phone, get_health QUEUED → SUCCEEDED with observed result JSON, English and 390px layout, logout redirect
- Result JSON contained `source`, `model=gateway-simulator`, `os_version`, and `device_status`. No battery percentage was invented.

## CI evidence

GitHub Actions on commit `25962995d8a9090fcf84c87b4c4e4d72753f4266` (PR #5):

- `CI / api` succeeded, including `python -m pytest tests/test_m3_acceptance.py` → `4 passed`
- `CI / web` succeeded
- `CI / compose` succeeded: `/healthz`, `/readyz`, and dashboard responded
- All 6 checks on the head commit completed without failures

## Decisions

- Enrollment tokens are one-time, hashed, and expire after 10 minutes. See `docs/adr/0006-m3-gateway-enrollment.md`.
- Gateway credentials use `amap_agent_*` service principals, separate from human sessions and the platform worker token.
- Device jobs use the M2 lease/fencing contract with `target_kind=device`.
- The only allowlisted device task is `device.get_health`.

## Limitations

- AC-11, AC-12, AC-13, AC-14, AC-15, AC-16, and AC-19 need owner-authorized Android devices, distinct networks, and Tailscale or equivalent private access.
- No real device counts, screenshots, or network results are recorded.
- Docker Engine is unavailable on this VM, so Compose `up` is left to CI.
- Production readiness is not claimed.
- M4 must not start while real-device M3 criteria remain blocked.

## Next action

Keep AC-11 through AC-16 and AC-19 blocked until the owner provides authorized Android devices, distinct networks, and Tailscale or equivalent private access. Do not start M4.
