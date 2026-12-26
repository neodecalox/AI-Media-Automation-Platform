from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from health_server import env_port, serve  # noqa: E402


def ffmpeg_status() -> str:
    binary = shutil.which("ffmpeg")
    if not binary:
        return "unavailable"
    try:
        completed = subprocess.run(
            [binary, "-version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unavailable"
    return "ok" if completed.returncode == 0 else "unavailable"


def ready() -> dict[str, object]:
    ffmpeg = ffmpeg_status()
    return {
        "status": "ready" if ffmpeg == "ok" else "not_ready",
        "service": "worker-cpu",
        "milestone": "M0",
        "checks": {"ffmpeg": ffmpeg},
        "note": "Media jobs are not enabled until M2.",
    }


if __name__ == "__main__":
    serve("worker-cpu", ready, env_port(8011))
