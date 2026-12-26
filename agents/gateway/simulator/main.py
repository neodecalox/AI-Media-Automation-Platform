"""Gateway simulator. Reports a labeled simulator device and never fabricates phone telemetry."""

from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "services" / "common"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from health_server import env_port, serve  # noqa: E402
from runtime import AgentError, run_loop, simulator_inventory  # noqa: E402


def ready() -> dict[str, object]:
    enrolled = bool(os.getenv("AMAP_AGENT_TOKEN") or os.getenv("AMAP_ENROLLMENT_TOKEN"))
    return {
        "status": "ready",
        "service": "gateway-simulator",
        "milestone": "M3",
        "role": "simulator",
        "enrollment_configured": enrolled,
        "devices": simulator_inventory() if enrolled else [],
        "note": "Simulator devices are labeled as simulator. No real Android telemetry is invented.",
    }


def loop() -> None:
    if not (os.getenv("AMAP_AGENT_TOKEN") or os.getenv("AMAP_ENROLLMENT_TOKEN")):
        return
    try:
        run_loop(simulator=True)
    except AgentError:
        return


if __name__ == "__main__":
    thread = threading.Thread(target=loop, name="gateway-simulator-loop", daemon=True)
    thread.start()
    serve("gateway-simulator", ready, env_port(8012))
