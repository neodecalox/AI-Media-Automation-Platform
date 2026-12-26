# Architecture overview

The control plane is a modular monolith:

- `apps/web` renders the dashboard
- `apps/api` serves health, readiness, and later tenant APIs
- PostgreSQL stores business state
- Redis is reserved for execution/notification
- Object storage holds media bytes starting in M1

Execution-plane processes:

- `services/orchestrator` reconciles expired leases and publishes outbox notifications
- `services/worker-cpu` claims trim/render jobs and runs FFmpeg
- `agents/gateway/simulator` enrolls as a labeled simulator and runs allowlisted diagnostics
- `agents/gateway/agent.py` is the outbound host agent with local ADB detection

See `docs/adr/0001-architecture.md`.
