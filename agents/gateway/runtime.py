from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime


class AgentError(RuntimeError):
    pass


def api_base() -> str:
    return os.getenv("AMAP_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


def request_json(path: str, payload: dict | None = None, token: str | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        f"{api_base()}{path}",
        data=data if payload is not None else b"{}",
        method="POST" if payload is not None or path.endswith("/claim") or path.endswith("/rotate") else "GET",
        headers=headers,
    )
    if path.endswith("/claim") or path.endswith("/rotate") or path.endswith("/reconcile"):
        request = urllib.request.Request(
            f"{api_base()}{path}",
            data=b"{}",
            method="POST",
            headers=headers,
        )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise AgentError(f"{path} failed: {exc.code} {body}") from exc


def post(path: str, payload: dict, token: str | None = None) -> dict:
    return request_json(path, payload, token)


def detect_adb_devices() -> list[dict]:
    binary = shutil.which("adb")
    if not binary:
        return []
    completed = subprocess.run(
        [binary, "devices", "-l"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    if completed.returncode != 0:
        return []
    devices = []
    for line in completed.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        status = "AVAILABLE" if state == "device" else "UNAUTHORIZED" if state == "unauthorized" else "OFFLINE"
        devices.append(
            {
                "device_identifier": serial,
                "label": serial,
                "kind": "android",
                "status": status,
                "capabilities": ["device.get_health"] if status == "AVAILABLE" else [],
                "metadata": {"adb_state": state, "connectivity": "usb"},
            }
        )
    return devices


def simulator_inventory() -> list[dict]:
    identifier = os.getenv("AMAP_SIMULATOR_DEVICE_ID", "simulator-local")
    return [
        {
            "device_identifier": identifier,
            "label": "Gateway simulator",
            "kind": "simulator",
            "status": "AVAILABLE",
            "capabilities": ["device.get_health"],
            "metadata": {
                "os_version": platform.platform(),
                "model": "gateway-simulator",
                "connectivity": "local-process",
            },
        }
    ]


def observe_health(kind: str, serial: str | None = None) -> dict:
    observed_at = datetime.now(UTC).isoformat()
    if kind == "simulator":
        return {
            "device_status": "AVAILABLE",
            "source": "simulator",
            "observed_at": observed_at,
            "model": "gateway-simulator",
            "os_version": platform.platform(),
        }
    binary = shutil.which("adb")
    if not binary or not serial:
        raise AgentError("ADB is not available for a real device diagnostic")
    state = subprocess.run(
        [binary, "-s", serial, "get-state"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    version = subprocess.run(
        [binary, "-s", serial, "shell", "getprop", "ro.build.version.release"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    model = subprocess.run(
        [binary, "-s", serial, "shell", "getprop", "ro.product.model"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    result = {
        "device_status": "AVAILABLE" if state.stdout.strip() == "device" else "OFFLINE",
        "source": "adb",
        "observed_at": observed_at,
        "adb_state": state.stdout.strip() or state.stderr.strip(),
        "os_version": version.stdout.strip() or None,
        "model": model.stdout.strip() or None,
    }
    battery = subprocess.run(
        [binary, "-s", serial, "shell", "dumpsys", "battery"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    for line in battery.stdout.splitlines():
        if "level:" in line:
            try:
                result["battery_percent"] = int(line.split(":", 1)[1].strip())
            except ValueError:
                pass
    return result


def enroll_if_needed() -> str:
    existing = os.getenv("AMAP_AGENT_TOKEN", "").strip()
    if existing:
        return existing
    enrollment = os.getenv("AMAP_ENROLLMENT_TOKEN", "").strip()
    if not enrollment:
        raise AgentError("AMAP_ENROLLMENT_TOKEN or AMAP_AGENT_TOKEN is required")
    body = post(
        "/api/v1/agent/enroll",
        {
            "enrollment_token": enrollment,
            "label": os.getenv("AMAP_GATEWAY_LABEL", "gateway"),
            "os": platform.system().lower(),
            "agent_version": "0.3.0",
            "capabilities": ["device.get_health"],
        },
    )
    return str(body["credential"])


def run_loop(*, simulator: bool) -> None:
    token = enroll_if_needed()
    serials: dict[str, str] = {}
    while True:
        post("/api/v1/agent/heartbeat", {"os": platform.system().lower(), "agent_version": "0.3.0"}, token)
        devices = simulator_inventory() if simulator else detect_adb_devices()
        serials = {item["device_identifier"]: item["device_identifier"] for item in devices}
        post("/api/v1/agent/inventory", {"devices": devices}, token)
        try:
            claimed = post("/api/v1/agent/jobs/claim", {}, token)
        except AgentError:
            time.sleep(2)
            continue
        job_id = claimed["job_id"]
        fencing = claimed["fencing_token"]
        post(f"/api/v1/agent/jobs/{job_id}/lease", {"fencing_token": fencing}, token)
        if claimed.get("type") != "device.get_health":
            post(
                f"/api/v1/agent/jobs/{job_id}/fail",
                {"fencing_token": fencing, "error_code": "task_not_allowlisted", "retryable": False},
                token,
            )
            continue
        kind = "simulator" if simulator else "android"
        serial = None if simulator else next(iter(serials), None)
        try:
            result = observe_health(kind, serial)
            post(
                f"/api/v1/agent/jobs/{job_id}/complete",
                {"fencing_token": fencing, "result": result},
                token,
            )
        except AgentError:
            post(
                f"/api/v1/agent/jobs/{job_id}/fail",
                {"fencing_token": fencing, "error_code": "diagnostic_failed", "retryable": True},
                token,
            )
        time.sleep(1)
