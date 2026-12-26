from __future__ import annotations

import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from health_server import env_port, serve  # noqa: E402
from runner import WorkerError, api_base, process_once, worker_token  # noqa: E402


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
    token_ok = True
    try:
        worker_token()
    except WorkerError:
        token_ok = False
    status = "ready" if ffmpeg == "ok" and token_ok else "not_ready"
    return {
        "status": status,
        "service": "worker-cpu",
        "milestone": "M2",
        "checks": {"ffmpeg": ffmpeg, "worker_token": "ok" if token_ok else "unavailable"},
        "note": "CPU worker claims trim/render jobs and runs FFmpeg.",
    }


def loop() -> None:
    while True:
        try:
            processed = process_once(api_base(), worker_token())
            if not processed:
                time.sleep(1)
        except Exception:
            time.sleep(2)


if __name__ == "__main__":
    thread = threading.Thread(target=loop, name="worker-cpu-loop", daemon=True)
    thread.start()
    serve("worker-cpu", ready, env_port(8011))
