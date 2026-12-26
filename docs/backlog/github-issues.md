# Local GitHub issue manifest

GitHub Issues are enabled on `neodecalox/AI-Media-Automation-Platform`, but this agent did not create issues or a GitHub Project. The `gh` CLI in this environment is read-only, and the PRD says not to claim project creation without authorization.

Use this manifest to create issues later.

| ID | Title | Milestone | Depends on |
|---|---|---|---|
| P0-001 | Audit repository, ADRs, lockfiles | M0 | none |
| P0-002 | Scaffold web/API/contracts, Compose, health/readiness | M0 | P0-001 |
| P0-003 | Secrets, env conventions, private network baseline | M0 | P0-002 |
| P0-004 | GitHub conventions and CI | M0 | P0-002 |
| P0-005 | Identity, tenants, RBAC | M1 | M0 exit |
| P0-006 | Assets signed upload/download and validation | M1 | P0-005 |
| P0-007 | Audit, usage, entitlements | M1 | P0-005 |
| P0-008 | Dashboard shell and project list | M1 | P0-005 |
| P0-009 | Job state machine, lease, fencing | M2 | M1 exit |
| P0-010 | CPU worker and FFmpeg trim/render | M2 | P0-009 |
| P0-011 | Workflow templates and job UI | M2 | P0-009 |
| P0-012 | Cancel, retry, usage dedupe | M2 | P0-009 |
| P0-013 | Gateway enrollment and simulator | M3 | M2 exit |
| P0-014 | Agent runtime, heartbeat, inventory | M3 | P0-013 |
| P0-015 | Claim API and allowlisted diagnostics | M3 | P0-014 |
| P0-016 | Device Manager UI | M3 | P0-015 |
| P0-017 | Tailscale and real Android networks A/B | M3 | owner devices/tailnet |
| P0-018 | Offline and adversarial boundary tests | M3 | P0-017 |
| P0-019 | GHCR, CI/CD, staging | M4 | M3 exit |
| P0-020 | Monitoring, backup, restore drill | M4 | P0-019 |
| P0-021 | Pilot security/load/accessibility review | M4 | P0-020 |
