import os

import pytest

from amap_api.config import get_settings

UNREACHABLE_DATABASE_URL = "postgresql+psycopg://amap:invalid@127.0.0.1:1/amap"
UNREACHABLE_REDIS_URL = "redis://127.0.0.1:1/0"


@pytest.fixture(autouse=True)
def isolate_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AMAP_ENV", "test")
    monkeypatch.setenv("AMAP_WEB_ORIGIN", "http://localhost:3000")
    if os.getenv("AMAP_INTEGRATION") == "1":
        get_settings.cache_clear()
        yield
        get_settings.cache_clear()
        return

    monkeypatch.setenv("AMAP_DATABASE_URL", UNREACHABLE_DATABASE_URL)
    monkeypatch.setenv("AMAP_REDIS_URL", UNREACHABLE_REDIS_URL)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
