# Contracts

OpenAPI for the control plane lives in `openapi.yaml`.

M0 exposes health, readiness, and bootstrap system status. Later milestones extend this document; they must keep the standard error envelope:

```json
{ "error": { "code": "MACHINE_READABLE", "message": "human message", "request_id": "uuid", "details": {} } }
```
