from fastapi.testclient import TestClient

from amap_api.main import app

client = TestClient(app)


def test_healthz_reports_process_liveness() -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "api"}
    assert response.headers["X-Request-ID"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_readyz_returns_503_when_dependencies_are_unreachable() -> None:
    response = client.get("/readyz")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"] == "unavailable"
    assert body["checks"]["redis"] == "unavailable"


def test_unknown_route_uses_standard_error_envelope() -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["error"]["request_id"]
    assert "traceback" not in str(body).lower()


def test_system_status_does_not_fabricate_operational_counts() -> None:
    response = client.get("/api/v1/system/status")
    assert response.status_code == 200
    body = response.json()
    assert body["production_ready"] is False
    assert body["milestone"] == "M3"
    serialized = str(body).lower()
    for forbidden in ("online_gateways", "device_count", "demo", "sample_telemetry"):
        assert forbidden not in serialized
    assert body["modules"]["core"] == "saas_core"
    assert body["modules"]["device"] == "gateway_enrollment"
    assert body["modules"]["workflow"] == "orchestration"
