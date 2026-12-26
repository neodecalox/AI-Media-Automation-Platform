# Tailscale runbook (template)

This file is a policy template, not a live tailnet configuration.

## Intent

- Default deny
- Gateways may reach only the control HTTPS endpoint
- Workers may reach the control API
- No gateway-to-gateway traffic
- No PostgreSQL, Redis, ADB, or Docker socket on the tailnet
- Tailscale identity does not replace application credentials

## Not done in M0

No tailnet was created. AC-11 through AC-19 remain blocked until the owner provides a legitimate Tailscale account and distinct test networks.

Validate grant/ACL syntax against current Tailscale documentation before applying any policy.
