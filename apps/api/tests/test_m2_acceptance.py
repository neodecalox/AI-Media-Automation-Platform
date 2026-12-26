from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient
from tests.m1_helpers import (
    auth_header,
    create_org,
    make_video,
    register_and_login,
    unique_email,
)

pytestmark = pytest.mark.skipif(
    os.getenv("AMAP_INTEGRATION") != "1",
    reason="M2 acceptance tests require live PostgreSQL",
)

WORKER_TOKEN = "test-worker-token-value-32chars-min"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("AMAP_ENV", "test")
    monkeypatch.setenv("AMAP_AUTH_SECRET", "test-auth-secret-value-32chars-min")
    monkeypatch.setenv("AMAP_WORKER_TOKEN", WORKER_TOKEN)
    monkeypatch.setenv("AMAP_STORAGE_BACKEND", "local")
    monkeypatch.setenv("AMAP_STORAGE_ROOT", str(tmp_path / "objects"))
    monkeypatch.setenv("AMAP_PUBLIC_API_BASE_URL", "http://testserver")
    monkeypatch.setenv("AMAP_JOB_LEASE_SECONDS", "30")
    from amap_api.config import get_settings
    from amap_api.db import reset_engine
    from amap_api.main import app

    get_settings.cache_clear()
    reset_engine()
    from sqlalchemy import text

    from amap_api.db import get_engine

    with get_engine().begin() as connection:
        connection.execute(text("SELECT set_config('app.worker', 'true', true)"))
        connection.execute(
            text(
                """
                UPDATE jobs
                SET state = 'CANCELED', updated_at = now()
                WHERE state NOT IN ('SUCCEEDED', 'FAILED', 'CANCELED')
                """
            )
        )
    with TestClient(app) as test_client:
        yield test_client
    reset_engine()
    get_settings.cache_clear()


def worker_header() -> dict[str, str]:
    return {"Authorization": f"Bearer {WORKER_TOKEN}"}


def upload_ready_video(client: TestClient, token: str, org_id: str, tmp_path: Path) -> dict:
    video_path = make_video(tmp_path / f"{org_id}.mp4")
    video_bytes = video_path.read_bytes()
    created = client.post(
        "/api/v1/assets/uploads",
        headers=auth_header(token, org_id),
        json={
            "filename": "source.mp4",
            "content_type": "video/mp4",
            "bytes": len(video_bytes),
            "rights_confirmed": True,
        },
    )
    assert created.status_code == 200, created.text
    upload_url = created.json()["upload_url"]
    parsed = urlparse(upload_url)
    put = client.put(f"{parsed.path}?{parsed.query}", content=video_bytes)
    assert put.status_code == 204, put.text
    completed = client.post(
        f"/api/v1/assets/{created.json()['id']}/complete",
        headers=auth_header(token, org_id),
    )
    assert completed.status_code == 200, completed.text
    return completed.json()


def submit_trim_job(
    client: TestClient,
    token: str,
    org_id: str,
    asset_id: str,
    idempotency_key: str,
) -> dict:
    response = client.post(
        "/api/v1/jobs",
        headers={**auth_header(token, org_id), "Idempotency-Key": idempotency_key},
        json={
            "type": "clip.trim_render",
            "inputs": {"asset_id": asset_id},
            "output_constraints": {
                "start_seconds": 0.2,
                "end_seconds": 0.8,
                "aspect_ratio": "16:9",
            },
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def process_claimed_job(client: TestClient, claim: dict, tmp_path: Path) -> dict:
    start = client.post(
        f"/api/v1/internal/worker/jobs/{claim['job_id']}/start",
        headers=worker_header(),
        json={"fencing_token": claim["fencing_token"]},
    )
    assert start.status_code == 200, start.text
    source = tmp_path / f"{claim['job_id']}-in.mp4"
    output = tmp_path / f"{claim['job_id']}-out.mp4"
    download = client.get(claim["input_download_url"].replace("http://testserver", ""))
    assert download.status_code == 200, download.text
    source.write_bytes(download.content)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            str(claim["payload"]["start_seconds"]),
            "-to",
            str(claim["payload"]["end_seconds"]),
            "-i",
            str(source),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(output),
        ],
        check=True,
        capture_output=True,
    )
    rendered = output.read_bytes()
    upload = client.put(
        claim["output_upload_url"].replace("http://testserver", ""),
        content=rendered,
    )
    assert upload.status_code in {200, 204}, upload.text
    complete = client.post(
        f"/api/v1/internal/worker/jobs/{claim['job_id']}/complete",
        headers=worker_header(),
        json={
            "fencing_token": claim["fencing_token"],
            "output_asset_id": claim["output_asset_id"],
            "bytes": len(rendered),
        },
    )
    assert complete.status_code == 200, complete.text
    return complete.json()


def test_ac05_trim_render_job_runs_real_ffmpeg(client: TestClient, tmp_path: Path) -> None:
    user = register_and_login(client, unique_email("clip"))
    org = create_org(client, user["access_token"], "Clip Org")
    asset = upload_ready_video(client, user["access_token"], org["id"], tmp_path)
    job = submit_trim_job(client, user["access_token"], org["id"], asset["id"], "ac05-trim")
    assert job["state"] == "QUEUED"

    claim = client.post("/api/v1/internal/worker/jobs/claim", headers=worker_header())
    assert claim.status_code == 200, claim.text
    claimed = claim.json()
    assert claimed["job_id"] == job["id"]
    assert claimed["state"] in {"ASSIGNED", "RUNNING"}

    finished = process_claimed_job(client, claimed, tmp_path)
    assert finished["state"] == "SUCCEEDED"
    assert finished["output_asset_ids"]

    detail = client.get(
        f"/api/v1/jobs/{job['id']}",
        headers=auth_header(user["access_token"], org["id"]),
    )
    assert detail.status_code == 200
    body = detail.json()
    assert body["state"] == "SUCCEEDED"
    events = client.get(
        f"/api/v1/jobs/{job['id']}/events",
        headers=auth_header(user["access_token"], org["id"]),
    )
    assert events.status_code == 200
    states = [item["event_type"] for item in events.json()["items"]]
    assert "job.submitted" in states
    assert "job.claimed" in states
    assert "job.succeeded" in states

    output_id = body["output_asset_ids"][0]
    download = client.get(
        f"/api/v1/assets/{output_id}/download-url",
        headers=auth_header(user["access_token"], org["id"]),
    )
    assert download.status_code == 200
    parsed = urlparse(download.json()["url"])
    media = client.get(f"{parsed.path}?{parsed.query}")
    assert media.status_code == 200
    output_path = tmp_path / "ac05-out.mp4"
    output_path.write_bytes(media.content)
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(output_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    duration = float(probe.stdout.strip())
    assert 0.4 <= duration <= 0.8


def test_ac07_idempotency_and_single_active_lease(client: TestClient, tmp_path: Path) -> None:
    user = register_and_login(client, unique_email("idem"))
    org = create_org(client, user["access_token"], "Idem Org")
    asset = upload_ready_video(client, user["access_token"], org["id"], tmp_path)
    first = submit_trim_job(client, user["access_token"], org["id"], asset["id"], "same-key")
    second = submit_trim_job(client, user["access_token"], org["id"], asset["id"], "same-key")
    assert first["id"] == second["id"]
    assert first["state"] == second["state"]

    results: list[int] = []

    def claim_once() -> None:
        response = client.post("/api/v1/internal/worker/jobs/claim", headers=worker_header())
        results.append(response.status_code)

    threads = [threading.Thread(target=claim_once) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results.count(200) == 1
    assert results.count(409) == 1


def test_ac08_reconcile_after_worker_loss_without_duplicate_usage(
    client: TestClient, tmp_path: Path
) -> None:
    user = register_and_login(client, unique_email("recover"))
    org = create_org(client, user["access_token"], "Recover Org")
    asset = upload_ready_video(client, user["access_token"], org["id"], tmp_path)
    job = submit_trim_job(client, user["access_token"], org["id"], asset["id"], "ac08-recover")

    first_claim = client.post("/api/v1/internal/worker/jobs/claim", headers=worker_header())
    assert first_claim.status_code == 200, first_claim.text
    stale = first_claim.json()

    expired = client.post(
        "/api/v1/internal/orchestrator/reconcile",
        headers=worker_header(),
        json={"expire_job_id": job["id"]},
    )
    assert expired.status_code == 200, expired.text

    second_claim = client.post("/api/v1/internal/worker/jobs/claim", headers=worker_header())
    assert second_claim.status_code == 200, second_claim.text
    fresh = second_claim.json()
    assert fresh["job_id"] == job["id"]
    assert fresh["fencing_token"] != stale["fencing_token"]

    stale_complete = client.post(
        f"/api/v1/internal/worker/jobs/{job['id']}/complete",
        headers=worker_header(),
        json={
            "fencing_token": stale["fencing_token"],
            "output_asset_id": stale["output_asset_id"],
            "bytes": 12,
        },
    )
    assert stale_complete.status_code == 409

    finished = process_claimed_job(client, fresh, tmp_path)
    assert finished["state"] == "SUCCEEDED"

    replay = client.post(
        f"/api/v1/internal/worker/jobs/{job['id']}/complete",
        headers=worker_header(),
        json={
            "fencing_token": fresh["fencing_token"],
            "output_asset_id": fresh["output_asset_id"],
            "bytes": 12,
        },
    )
    assert replay.status_code == 200
    assert replay.json()["state"] == "SUCCEEDED"

    usage = client.get("/api/v1/usage", headers=auth_header(user["access_token"], org["id"]))
    assert usage.status_code == 200
    job_metrics = [row for row in usage.json()["ledger"] if row["metric"] == "job_render"]
    assert len(job_metrics) == 1
    assert job_metrics[0]["quantity"] == 1

    detail = client.get(
        f"/api/v1/jobs/{job['id']}",
        headers=auth_header(user["access_token"], org["id"]),
    )
    assert len(detail.json()["output_asset_ids"]) == 1


def test_ac09_cancel_queued_and_running_jobs(client: TestClient, tmp_path: Path) -> None:
    user = register_and_login(client, unique_email("cancel"))
    org = create_org(client, user["access_token"], "Cancel Org")
    asset = upload_ready_video(client, user["access_token"], org["id"], tmp_path)

    queued = submit_trim_job(client, user["access_token"], org["id"], asset["id"], "cancel-queued")
    canceled = client.post(
        f"/api/v1/jobs/{queued['id']}/cancel",
        headers=auth_header(user["access_token"], org["id"]),
    )
    assert canceled.status_code == 200, canceled.text
    assert canceled.json()["state"] == "CANCELED"

    running = submit_trim_job(client, user["access_token"], org["id"], asset["id"], "cancel-running")
    claim = client.post("/api/v1/internal/worker/jobs/claim", headers=worker_header())
    assert claim.status_code == 200, claim.text
    started = client.post(
        f"/api/v1/internal/worker/jobs/{running['id']}/start",
        headers=worker_header(),
        json={"fencing_token": claim.json()["fencing_token"]},
    )
    assert started.status_code == 200
    requested = client.post(
        f"/api/v1/jobs/{running['id']}/cancel",
        headers=auth_header(user["access_token"], org["id"]),
    )
    assert requested.status_code == 200, requested.text
    assert requested.json()["state"] == "RUNNING"
    assert requested.json()["cancel_requested_at"]

    ack = client.post(
        f"/api/v1/internal/worker/jobs/{running['id']}/cancel-ack",
        headers=worker_header(),
        json={"fencing_token": claim.json()["fencing_token"]},
    )
    assert ack.status_code == 200, ack.text
    assert ack.json()["state"] == "CANCELED"


def test_cross_tenant_job_access_is_denied(client: TestClient, tmp_path: Path) -> None:
    user_a = register_and_login(client, unique_email("joba"))
    user_b = register_and_login(client, unique_email("jobb"))
    org_a = create_org(client, user_a["access_token"], "Job Tenant A")
    org_b = create_org(client, user_b["access_token"], "Job Tenant B")
    asset_b = upload_ready_video(client, user_b["access_token"], org_b["id"], tmp_path)
    job_b = submit_trim_job(client, user_b["access_token"], org_b["id"], asset_b["id"], "tenant-b")

    denied = client.get(
        f"/api/v1/jobs/{job_b['id']}",
        headers=auth_header(user_a["access_token"], org_a["id"]),
    )
    assert denied.status_code == 404
    denied_cancel = client.post(
        f"/api/v1/jobs/{job_b['id']}/cancel",
        headers=auth_header(user_a["access_token"], org_a["id"]),
    )
    assert denied_cancel.status_code == 404
