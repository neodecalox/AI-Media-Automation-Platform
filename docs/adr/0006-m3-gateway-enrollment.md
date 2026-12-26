# ADR 0006: Gateway enrollment and allowlisted diagnostics

- Status: Accepted for M3
- Date: 2026-12-26

## Context

M3 requires outbound customer gateways, one-time enrollment, inventory, and allowlisted device diagnostics. Real Android and multi-network Tailscale tests need owner-provided devices and networks. Simulator tests cannot replace those real-device criteria.

## Decision

- Owners and admins create a one-time enrollment token. The API stores only the hash, expiry, nonce, tenant, and label.
- The agent redeems the token over the control-plane API and receives a gateway service credential. Human sessions cannot call agent routes.
- Heartbeats use server time. A gateway is offline after 60 seconds without a heartbeat.
- Inventory stores a hash of the local device identifier plus safe metadata. Unauthorized devices cannot receive jobs.
- The only P0 device task is `device.get_health`. Parameters must be empty. Results may include only observed diagnostic fields.
- The simulator reports a labeled simulator device and process-observed facts. It does not invent phone battery or model values.
- The host agent detects local `adb devices` and runs fixed `adb -s <serial> ...` commands. ADB is never published beyond the local host.

## Consequences

AC-17, AC-18, and AC-20 can run in CI with the simulator. AC-11 through AC-16 and AC-19 stay blocked until authorized devices, distinct networks, and tailnet access exist.
