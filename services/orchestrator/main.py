from __future__ import annotations

import os
import sys
from pathlib import Path

import redis

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from health_server import env_port, serve  # noqa: E402


def ready() -> dict[str, object]:
    redis_url = os.getenv("AMAP_REDIS_URL", "redis://redis:6379/0")
    try:
        client = redis.Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
        client.ping()
        client.close()
        redis_status = "ok"
    except Exception:
        redis_status = "unavailable"
    status = "ready" if redis_status == "ok" else "not_ready"
    return {
        "status": status,
        "service": "orchestrator",
        "milestone": "M0",
        "checks": {"redis": redis_status},
        "note": "Job dispatch is not enabled until M2.",
    }


if __name__ == "__main__":
    serve("orchestrator", ready, env_port(8010))
