import os

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.skipif(
    os.getenv("AMAP_INTEGRATION") != "1",
    reason="Integration checks require live PostgreSQL and Redis",
)


def test_readyz_ok_against_live_dependencies() -> None:
    from amap_api.config import get_settings
    from amap_api.main import app

    get_settings.cache_clear()
    client = TestClient(app)
    response = client.get("/readyz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"] == "ok"
    assert body["checks"]["redis"] == "ok"
