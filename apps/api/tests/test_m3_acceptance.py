from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.m1_helpers import auth_header, create_org, register_and_login, unique_email

pytestmark = pytest.mark.skipif(
    os.getenv("AMAP_INTEGRATION") != "1",
    reason="M3 acceptance tests require live PostgreSQL",
)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("AMAP_ENV", "test")
    monkeypatch.setenv("AMAP_AUTH_SECRET", "test-auth-secret-value-32chars-min")
    monkeypatch.setenv("AMAP_WORKER_TOKEN", "test-worker-token-value-32chars-min")
    monkeypatch.setenv("AMAP_STORAGE_BACKEND", "local")
    from amap_api.config import get_settings
    from amap_api.db import reset_engine
    from amap_api.main import app

    get_settings.cache_clear()
    reset_engine()
    with TestClient(app) as test_client:
        yield test_client
    reset_engine()
    get_settings.cache_clear()


def owner_org(client: TestClient, prefix: str) -> tuple[str, str]:
    session = register_and_login(client, unique_email(prefix))
    org = create_org(client, session["access_token"], f"{prefix} org")
    return session["access_token"], org["id"]


def enroll_simulator(client: TestClient, token: str, org_id: str, label: str = "sim") -> dict:
    created = client.post(
        "/api/v1/gateway-enrollments",
        headers=auth_header(token, org_id),
        json={"label": label},
    )
    assert created.status_code == 200, created.text
    enrolled = client.post(
        "/api/v1/agent/enroll",
        json={
            "enrollment_token": created.json()["enrollment_token"],
            "label": label,
            "os": "simulator",
            "agent_version": "0.3.0",
            "capabilities": ["device.get_health"],
        },
    )
    assert enrolled.status_code == 200, enrolled.text
    return {"enrollment": created.json(), "gateway": enrolled.json()}


def agent_header(credential: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {credential}"}


def report_simulator_device(client: TestClient, credential: str, identifier: str, status: str = "AVAILABLE") -> dict:
    inventory = client.post(
        "/api/v1/agent/inventory",
        headers=agent_header(credential),
        json={
            "devices": [
                {
                    "device_identifier": identifier,
                    "label": identifier,
                    "kind": "simulator",
                    "status": status,
                    "capabilities": ["device.get_health"],
                    "metadata": {"model": "gateway-simulator", "os_version": "test-os"},
                }
            ]
        },
    )
    assert inventory.status_code == 200, inventory.text
    matches = [item for item in inventory.json()["items"] if item["label"] == identifier]
    assert matches, inventory.text
    return matches[0]


def test_ac20_simulator_enroll_heartbeat_inventory_and_health(client: TestClient) -> None:
    token, org_id = owner_org(client, "m3-sim")
    enrolled = enroll_simulator(client, token, org_id)
    credential = enrolled["gateway"]["credential"]
    heartbeat = client.post("/api/v1/agent/heartbeat", headers=agent_header(credential), json={"os": "simulator"})
    assert heartbeat.status_code == 200, heartbeat.text
    device = report_simulator_device(client, credential, f"sim-{uuid4().hex[:8]}")
    assert device["kind"] == "simulator"
    submitted = client.post(
        "/api/v1/jobs",
        headers={**auth_header(token, org_id), "Idempotency-Key": str(uuid4())},
        json={
            "type": "device.get_health",
            "inputs": {"device_id": device["id"]},
            "output_constraints": {},
        },
    )
    assert submitted.status_code == 200, submitted.text
    claimed = client.post("/api/v1/agent/jobs/claim", headers=agent_header(credential))
    assert claimed.status_code == 200, claimed.text
    job_id = claimed.json()["job_id"]
    fencing = claimed.json()["fencing_token"]
    started = client.post(
        f"/api/v1/agent/jobs/{job_id}/lease",
        headers=agent_header(credential),
        json={"fencing_token": fencing},
    )
    assert started.status_code == 200, started.text
    completed = client.post(
        f"/api/v1/agent/jobs/{job_id}/complete",
        headers=agent_header(credential),
        json={
            "fencing_token": fencing,
            "result": {
                "device_status": "AVAILABLE",
                "source": "simulator",
                "observed_at": datetime.now(UTC).isoformat(),
                "model": "gateway-simulator",
                "os_version": "test-os",
            },
        },
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["state"] == "SUCCEEDED"
    assert completed.json()["result"]["source"] == "simulator"
    assert "battery_percent" not in completed.json()["result"]


def test_ac17_expired_reused_and_cross_tenant_denied(client: TestClient) -> None:
    token_a, org_a = owner_org(client, "m3-a")
    token_b, org_b = owner_org(client, "m3-b")
    created = client.post(
        "/api/v1/gateway-enrollments",
        headers=auth_header(token_a, org_a),
        json={"label": "expire-me"},
    )
    assert created.status_code == 200, created.text
    from sqlalchemy import text

    from amap_api.db import get_engine

    with get_engine().begin() as connection:
        connection.execute(text("SELECT set_config('app.worker', 'true', true)"))
        connection.execute(
            text("UPDATE gateway_enrollments SET expires_at = :expires WHERE id = :id"),
            {"expires": datetime.now(UTC) - timedelta(minutes=1), "id": created.json()["id"]},
        )
    expired = client.post(
        "/api/v1/agent/enroll",
        json={"enrollment_token": created.json()["enrollment_token"], "os": "simulator", "agent_version": "0.3.0"},
    )
    assert expired.status_code == 401

    enrolled = enroll_simulator(client, token_a, org_a, "reuse")
    reused = client.post(
        "/api/v1/agent/enroll",
        json={
            "enrollment_token": enrolled["enrollment"]["enrollment_token"],
            "os": "simulator",
            "agent_version": "0.3.0",
        },
    )
    assert reused.status_code == 401

    credential = enrolled["gateway"]["credential"]
    device = report_simulator_device(client, credential, f"sim-{uuid4().hex[:8]}")
    foreign_gateway = client.get(
        f"/api/v1/gateways/{enrolled['gateway']['gateway_id']}/devices",
        headers=auth_header(token_b, org_b),
    )
    assert foreign_gateway.status_code == 404
    foreign_devices = client.get("/api/v1/devices", headers=auth_header(token_b, org_b))
    assert foreign_devices.status_code == 200
    assert all(item["id"] != device["id"] for item in foreign_devices.json()["items"])
    foreign_job = client.post(
        "/api/v1/jobs",
        headers={**auth_header(token_b, org_b), "Idempotency-Key": str(uuid4())},
        json={"type": "device.get_health", "inputs": {"device_id": device["id"]}, "output_constraints": {}},
    )
    assert foreign_job.status_code == 404


def test_ac18_allowlist_params_unauthorized_and_expired_lease(client: TestClient) -> None:
    token, org_id = owner_org(client, "m3-sec")
    enrolled = enroll_simulator(client, token, org_id)
    credential = enrolled["gateway"]["credential"]
    device = report_simulator_device(client, credential, f"sim-{uuid4().hex[:8]}")
    blocked = client.post(
        "/api/v1/jobs",
        headers={**auth_header(token, org_id), "Idempotency-Key": str(uuid4())},
        json={"type": "device.shell", "inputs": {"device_id": device["id"]}, "output_constraints": {}},
    )
    assert blocked.status_code == 422
    unsafe = client.post(
        "/api/v1/jobs",
        headers={**auth_header(token, org_id), "Idempotency-Key": str(uuid4())},
        json={
            "type": "device.get_health",
            "inputs": {"device_id": device["id"]},
            "output_constraints": {"command": "id"},
        },
    )
    assert unsafe.status_code == 422
    unauthorized = report_simulator_device(client, credential, f"unauth-{uuid4().hex[:8]}", status="UNAUTHORIZED")
    denied = client.post(
        "/api/v1/jobs",
        headers={**auth_header(token, org_id), "Idempotency-Key": str(uuid4())},
        json={"type": "device.get_health", "inputs": {"device_id": unauthorized["id"]}, "output_constraints": {}},
    )
    assert denied.status_code == 409
    device = report_simulator_device(client, credential, device["label"])

    submitted = client.post(
        "/api/v1/jobs",
        headers={**auth_header(token, org_id), "Idempotency-Key": str(uuid4())},
        json={"type": "device.get_health", "inputs": {"device_id": device["id"]}, "output_constraints": {}},
    )
    claimed = client.post("/api/v1/agent/jobs/claim", headers=agent_header(credential))
    assert claimed.status_code == 200, claimed.text
    job_id = claimed.json()["job_id"]
    fencing = claimed.json()["fencing_token"]
    expired = client.post(
        "/api/v1/internal/orchestrator/reconcile",
        headers={"Authorization": "Bearer test-worker-token-value-32chars-min"},
        json={"expire_job_id": job_id},
    )
    assert expired.status_code == 200, expired.text
    stale = client.post(
        f"/api/v1/agent/jobs/{job_id}/complete",
        headers=agent_header(credential),
        json={
            "fencing_token": fencing,
            "result": {"device_status": "AVAILABLE", "source": "simulator"},
        },
    )
    assert stale.status_code == 409
    assert submitted.status_code == 200


def test_revoke_blocks_claim_and_rotate_replaces_credential(client: TestClient) -> None:
    token, org_id = owner_org(client, "m3-rev")
    enrolled = enroll_simulator(client, token, org_id)
    credential = enrolled["gateway"]["credential"]
    rotated = client.post("/api/v1/agent/credential/rotate", headers=agent_header(credential))
    assert rotated.status_code == 200, rotated.text
    stale = client.post("/api/v1/agent/heartbeat", headers=agent_header(credential), json={})
    assert stale.status_code == 401
    fresh = rotated.json()["credential"]
    heartbeat = client.post("/api/v1/agent/heartbeat", headers=agent_header(fresh), json={})
    assert heartbeat.status_code == 200
    revoked = client.post(
        f"/api/v1/gateways/{enrolled['gateway']['gateway_id']}/revoke",
        headers=auth_header(token, org_id),
    )
    assert revoked.status_code == 200, revoked.text
    denied = client.post("/api/v1/agent/jobs/claim", headers=agent_header(fresh))
    assert denied.status_code == 401
