from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from amap_api import __version__
from amap_api.config import get_settings
from amap_api.errors import register_exception_handlers
from amap_api.health import readiness_report
from amap_api.logging import configure_logging
from amap_api.routers import agent, assets, auth, gateways, jobs, orgs, projects, usage, worker

configure_logging(get_settings().log_level)
logger = logging.getLogger("amap.api")

app = FastAPI(
    title="AI Media Automation Platform API",
    version=__version__,
    docs_url="/api/v1/docs",
    redoc_url=None,
    openapi_url="/api/v1/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().web_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Request-ID",
        "Idempotency-Key",
        "X-Organization-Id",
    ],
)
register_exception_handlers(app)
app.include_router(auth.router)
app.include_router(orgs.router)
app.include_router(projects.router)
app.include_router(assets.router)
app.include_router(usage.router)
app.include_router(jobs.router)
app.include_router(gateways.router)
app.include_router(worker.router)
app.include_router(agent.router)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    logger.info(
        "request completed",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
        },
    )
    return response


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "api"}


@app.get("/readyz")
def readyz() -> JSONResponse:
    report = readiness_report(get_settings())
    status_code = 200 if report["status"] == "ready" else 503
    return JSONResponse(status_code=status_code, content=report)


@app.get("/api/v1/system/status")
def system_status() -> dict[str, object]:
    settings = get_settings()
    report = readiness_report(settings)
    return {
        "service": "api",
        "version": __version__,
        "environment": settings.env,
        "time_utc": datetime.now(UTC).isoformat(),
        "milestone": "M3",
        "production_ready": False,
        "checks": report["checks"],
        "modules": {
            "core": "saas_core",
            "device": "gateway_enrollment",
            "workflow": "orchestration",
            "clip": "trim_render_spike",
        },
    }
