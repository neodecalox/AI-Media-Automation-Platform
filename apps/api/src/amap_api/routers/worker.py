import hmac
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from amap_api.config import get_settings
from amap_api.db import get_session, set_rls_context
from amap_api.jobs import (
    ack_cancel,
    claim_job,
    complete_job,
    fail_job,
    heartbeat_job,
    publish_outbox,
    reconcile_leases,
    start_job,
)
from amap_api.models import Asset
from amap_api.storage import StorageError, get_storage

router = APIRouter(prefix="/api/v1/internal", tags=["worker"])


class FencingRequest(BaseModel):
    fencing_token: int


class HeartbeatRequest(FencingRequest):
    progress: int | None = Field(default=None, ge=0, le=100)


class CompleteRequest(FencingRequest):
    output_asset_id: UUID
    bytes: int | None = None


class FailRequest(FencingRequest):
    error_code: str = "worker_error"
    retryable: bool = True


class ReconcileRequest(BaseModel):
    expire_job_id: UUID | None = None


def require_worker(request: Request) -> str:
    settings = get_settings()
    header = request.headers.get("Authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    expected = settings.worker_token
    if len(expected) < 32 or not token or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Worker credential required")
    return token


@router.post("/worker/jobs/claim")
def worker_claim(
    db: Session = Depends(get_session),
    _: str = Depends(require_worker),
) -> dict:
    body = claim_job(db, get_settings(), executor_id="worker-cpu")
    db.commit()
    return body


@router.post("/worker/jobs/{job_id}/start")
def worker_start(
    job_id: UUID,
    payload: FencingRequest,
    db: Session = Depends(get_session),
    _: str = Depends(require_worker),
) -> dict:
    body = start_job(db, get_settings(), job_id, payload.fencing_token)
    db.commit()
    return body


@router.post("/worker/jobs/{job_id}/heartbeat")
def worker_heartbeat(
    job_id: UUID,
    payload: HeartbeatRequest,
    db: Session = Depends(get_session),
    _: str = Depends(require_worker),
) -> dict:
    body = heartbeat_job(db, get_settings(), job_id, payload.fencing_token, payload.progress)
    db.commit()
    return body


@router.post("/worker/jobs/{job_id}/complete")
def worker_complete(
    job_id: UUID,
    payload: CompleteRequest,
    db: Session = Depends(get_session),
    _: str = Depends(require_worker),
) -> dict:
    body = complete_job(db, get_settings(), job_id, payload.fencing_token, payload.output_asset_id)
    db.commit()
    return body


@router.post("/worker/jobs/{job_id}/fail")
def worker_fail(
    job_id: UUID,
    payload: FailRequest,
    db: Session = Depends(get_session),
    _: str = Depends(require_worker),
) -> dict:
    body = fail_job(
        db,
        get_settings(),
        job_id,
        payload.fencing_token,
        payload.error_code,
        payload.retryable,
    )
    db.commit()
    return body


@router.post("/worker/jobs/{job_id}/cancel-ack")
def worker_cancel_ack(
    job_id: UUID,
    payload: FencingRequest,
    db: Session = Depends(get_session),
    _: str = Depends(require_worker),
) -> dict:
    body = ack_cancel(db, job_id, payload.fencing_token)
    db.commit()
    return body


@router.api_route("/worker/assets/{asset_id}/content", methods=["GET", "PUT"])
async def worker_asset_content(
    asset_id: UUID,
    request: Request,
    db: Session = Depends(get_session),
    _: str = Depends(require_worker),
) -> Response:
    set_rls_context(db, user_id=None, tenant_id=None, worker=True)
    asset = db.scalar(select(Asset).where(Asset.id == asset_id, Asset.deleted_at.is_(None)))
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    storage = get_storage(get_settings())
    if request.method == "PUT":
        if asset.status not in {"pending_upload", "quarantined"}:
            raise HTTPException(status_code=409, detail="Asset is not awaiting upload")
        data = await request.body()
        storage.put_bytes(asset.object_key, data, asset.declared_mime_type)
        asset.status = "quarantined"
        asset.bytes = len(data)
        db.commit()
        return Response(status_code=204)
    if asset.status != "ready":
        raise HTTPException(status_code=404, detail="Asset is not available for download")
    try:
        data = storage.get_bytes(asset.object_key)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail="Asset object is missing") from exc
    return Response(content=data, media_type=asset.mime_type or "application/octet-stream")


@router.post("/orchestrator/reconcile")
def orchestrator_reconcile(
    payload: ReconcileRequest | None = None,
    db: Session = Depends(get_session),
    _: str = Depends(require_worker),
) -> dict:
    body = reconcile_leases(db, get_settings(), payload.expire_job_id if payload else None)
    db.commit()
    return body


@router.post("/orchestrator/dispatch")
def orchestrator_dispatch(
    db: Session = Depends(get_session),
    _: str = Depends(require_worker),
) -> dict:
    import redis

    settings = get_settings()
    client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
    try:
        published = publish_outbox(db, client)
        db.commit()
        return {"published": published}
    finally:
        client.close()
