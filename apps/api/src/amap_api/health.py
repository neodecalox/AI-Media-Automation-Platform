from __future__ import annotations

from typing import Literal

import redis
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from amap_api.config import Settings

CheckStatus = Literal["ok", "unavailable"]


def check_database(settings: Settings) -> CheckStatus:
    engine: Engine | None = None
    try:
        engine = create_engine(
            settings.database_url,
            pool_pre_ping=True,
            connect_args={"connect_timeout": int(settings.readiness_timeout_seconds)},
        )
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return "ok"
    except (SQLAlchemyError, OSError, ValueError):
        return "unavailable"
    finally:
        if engine is not None:
            engine.dispose()


def check_redis(settings: Settings) -> CheckStatus:
    client: redis.Redis | None = None
    try:
        client = redis.Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=settings.readiness_timeout_seconds,
            socket_timeout=settings.readiness_timeout_seconds,
        )
        if client.ping():
            return "ok"
        return "unavailable"
    except (redis.RedisError, OSError, ValueError):
        return "unavailable"
    finally:
        if client is not None:
            client.close()


def readiness_report(settings: Settings) -> dict[str, object]:
    checks = {
        "database": check_database(settings),
        "redis": check_redis(settings),
    }
    ready = all(status == "ok" for status in checks.values())
    return {
        "status": "ready" if ready else "not_ready",
        "checks": checks,
    }
