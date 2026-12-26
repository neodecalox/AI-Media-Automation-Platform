from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import redis

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from health_server import env_port, serve  # noqa: E402


def _post(path: str) -> dict[str, object]:
    token = os.getenv("AMAP_WORKER_TOKEN", "")
    api_base = os.getenv("AMAP_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    request = urllib.request.Request(
        f"{api_base}{path}",
        data=b"{}",
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def ready() -> dict[str, object]:
    redis_url = os.getenv("AMAP_REDIS_URL", "redis://redis:6379/0")
    try:
        client = redis.Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
        client.ping()
        client.close()
        redis_status = "ok"
    except Exception:
        redis_status = "unavailable"
    token_ok = len(os.getenv("AMAP_WORKER_TOKEN", "")) >= 32
    status = "ready" if redis_status == "ok" and token_ok else "not_ready"
    return {
        "status": status,
        "service": "orchestrator",
        "milestone": "M2",
        "checks": {"redis": redis_status, "worker_token": "ok" if token_ok else "unavailable"},
        "note": "Orchestrator reconciles leases and publishes outbox job notifications.",
    }


def loop() -> None:
    while True:
        try:
            _post("/api/v1/internal/orchestrator/reconcile")
            _post("/api/v1/internal/orchestrator/dispatch")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
            pass
        time.sleep(2)


if __name__ == "__main__":
    thread = threading.Thread(target=loop, name="orchestrator-loop", daemon=True)
    thread.start()
    serve("orchestrator", ready, env_port(8010))
