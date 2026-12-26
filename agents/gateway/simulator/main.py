"""Gateway simulator health stub. Real enrollment and device inventory arrive in M3."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "services" / "common"))
from health_server import env_port, serve  # noqa: E402


def ready() -> dict[str, object]:
    return {
        "status": "ready",
        "service": "gateway-simulator",
        "milestone": "M0",
        "role": "simulator",
        "devices": [],
        "note": "No real devices are attached. Empty inventory is intentional.",
    }


if __name__ == "__main__":
    serve("gateway-simulator", ready, env_port(8012))
