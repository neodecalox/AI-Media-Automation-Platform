from __future__ import annotations

import json
import os
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse


class WorkerError(RuntimeError):
    pass


def _request(method: str, url: str, token: str, payload: dict | None = None, data: bytes | None = None) -> tuple[int, bytes]:
    body = data
    headers = {"Authorization": f"Bearer {token}"}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def _download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def _upload(url: str, data: bytes) -> None:
    parsed = urlparse(url)
    request = urllib.request.Request(url, data=data, method="PUT")
    if parsed.path.endswith("/content"):
        request.add_header("Content-Type", "application/octet-stream")
    with urllib.request.urlopen(request, timeout=60) as response:
        if response.status not in {200, 204}:
            raise WorkerError("Output upload failed")


def render_trim(source: Path, output: Path, start_seconds: float, end_seconds: float, aspect_ratio: str) -> None:
    filters = {
        "16:9": "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2",
        "9:16": "scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2",
        "1:1": "scale=720:720:force_original_aspect_ratio=decrease,pad=720:720:(ow-iw)/2:(oh-ih)/2",
        "4:5": "scale=720:900:force_original_aspect_ratio=decrease,pad=720:900:(ow-iw)/2:(oh-ih)/2",
    }
    vf = filters.get(aspect_ratio, filters["16:9"])
    completed = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            str(start_seconds),
            "-to",
            str(end_seconds),
            "-i",
            str(source),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-an",
            "-movflags",
            "+faststart",
            str(output),
        ],
        check=False,
        capture_output=True,
        timeout=120,
    )
    if completed.returncode != 0 or not output.exists() or output.stat().st_size == 0:
        raise WorkerError("FFmpeg trim/render failed")


def process_once(api_base: str, token: str) -> bool:
    status, raw = _request("POST", f"{api_base}/api/v1/internal/worker/jobs/claim", token)
    if status == 409:
        return False
    if status != 200:
        raise WorkerError(f"Claim failed with status {status}")
    claim = json.loads(raw.decode("utf-8"))
    job_id = claim["job_id"]
    fencing = claim["fencing_token"]
    start_status, start_raw = _request(
        "POST",
        f"{api_base}/api/v1/internal/worker/jobs/{job_id}/start",
        token,
        {"fencing_token": fencing},
    )
    if start_status != 200:
        raise WorkerError("Job start failed")
    started = json.loads(start_raw.decode("utf-8"))
    if started.get("cancel_requested"):
        _request(
            "POST",
            f"{api_base}/api/v1/internal/worker/jobs/{job_id}/cancel-ack",
            token,
            {"fencing_token": fencing},
        )
        return True
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "input.mp4"
        output = Path(tmp) / "output.mp4"
        download_url = (
            f"{api_base}/api/v1/internal/worker/assets/{claim['input_asset_id']}/content"
        )
        status, payload_bytes = _request("GET", download_url, token)
        if status != 200:
            raise WorkerError("Input download failed")
        source.write_bytes(payload_bytes)
        heartbeat_status, heartbeat_raw = _request(
            "POST",
            f"{api_base}/api/v1/internal/worker/jobs/{job_id}/heartbeat",
            token,
            {"fencing_token": fencing, "progress": 40},
        )
        if heartbeat_status == 200 and json.loads(heartbeat_raw.decode("utf-8")).get("cancel_requested"):
            _request(
                "POST",
                f"{api_base}/api/v1/internal/worker/jobs/{job_id}/cancel-ack",
                token,
                {"fencing_token": fencing},
            )
            return True
        payload = claim["payload"]
        render_trim(
            source,
            output,
            float(payload["start_seconds"]),
            float(payload["end_seconds"]),
            str(payload.get("aspect_ratio", "16:9")),
        )
        rendered = output.read_bytes()
        upload_url = (
            f"{api_base}/api/v1/internal/worker/assets/{claim['output_asset_id']}/content"
        )
        upload_status, _ = _request("PUT", upload_url, token, data=rendered)
        if upload_status not in {200, 204}:
            raise WorkerError("Output upload failed")
        complete_status, _ = _request(
            "POST",
            f"{api_base}/api/v1/internal/worker/jobs/{job_id}/complete",
            token,
            {
                "fencing_token": fencing,
                "output_asset_id": claim["output_asset_id"],
                "bytes": len(rendered),
            },
        )
        if complete_status != 200:
            _request(
                "POST",
                f"{api_base}/api/v1/internal/worker/jobs/{job_id}/fail",
                token,
                {"fencing_token": fencing, "error_code": "complete_failed", "retryable": True},
            )
            raise WorkerError("Job completion failed")
    return True


def api_base() -> str:
    return os.getenv("AMAP_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


def worker_token() -> str:
    token = os.getenv("AMAP_WORKER_TOKEN", "")
    if len(token) < 32:
        raise WorkerError("AMAP_WORKER_TOKEN must be at least 32 characters")
    return token
