# Architecture overview (M0)

The control plane is a modular monolith:

- `apps/web` renders the dashboard
- `apps/api` serves health, readiness, and later tenant APIs
- PostgreSQL stores business state
- Redis is reserved for execution/notification
- Object storage holds media bytes starting in M1

Execution-plane processes in M0 only report health:

- `services/orchestrator`
- `services/worker-cpu` (checks that FFmpeg is installed)
- `agents/gateway/simulator` (empty inventory)

See `docs/adr/0001-architecture.md`.
