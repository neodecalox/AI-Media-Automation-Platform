"""Smoke-check local health endpoints. Does not invent service state."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

API = "http://127.0.0.1:8000"


def get(path: str) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(f"{API}{path}", timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            payload = {"raw": body}
        return exc.code, payload


def main() -> int:
    health_status, health = get("/healthz")
    ready_status, ready = get("/readyz")
    print(json.dumps({"healthz": {"status": health_status, "body": health}}, indent=2))
    print(json.dumps({"readyz": {"status": ready_status, "body": ready}}, indent=2))
    if health_status != 200:
        return 1
    if ready_status != 200:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
