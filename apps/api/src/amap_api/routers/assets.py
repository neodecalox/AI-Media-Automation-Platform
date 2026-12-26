from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from amap_api.audit import record_audit
from amap_api.config import get_settings
from amap_api.db import get_session, set_rls_context
from amap_api.deps import AuthContext, require_tenant_permission
from amap_api.media import MediaValidationError, validate_upload
from amap_api.models import Asset, Job, Project, UsageEvent
from amap_api.quotas import assert_media_quota
from amap_api.security import verify_object_token
from amap_api.storage import StorageError, get_storage, object_key

router = APIRouter(prefix="/api/v1/assets", tags=["assets"])


class UploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str
    bytes: int = Field(gt=0)
    project_id: UUID | None = None
    rights_confirmed: bool = False


def _serialize(asset: Asset) -> dict:
    return {
        "id": str(asset.id),
        "project_id": str(asset.project_id) if asset.project_id else None,
        "filename": asset.original_filename,
        "mime_type": asset.mime_type,
        "bytes": asset.bytes,
        "sha256": asset.sha256,
        "status": asset.status,
        "rejection_reason": asset.rejection_reason,
        "origin": (asset.source_json or {}).get("origin", "upload"),
        "created_at": asset.created_at.isoformat() if asset.created_at else None,
    }


def _get_asset(db: Session, tenant_id: UUID, asset_id: UUID) -> Asset:
    asset = db.scalar(
        select(Asset).where(
            Asset.id == asset_id,
            Asset.tenant_id == tenant_id,
            Asset.deleted_at.is_(None),
        )
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    return asset


@router.post("/uploads")
def create_upload(
    payload: UploadRequest,
    auth: AuthContext = Depends(require_tenant_permission("assets.write")),
    db: Session = Depends(get_session),
) -> dict:
    settings = get_settings()
    if not payload.rights_confirmed:
        raise HTTPException(status_code=422, detail="Rights confirmation is required before upload")
    if payload.bytes > settings.max_upload_bytes:
        raise HTTPException(status_code=422, detail="File exceeds the maximum upload size")
    if payload.project_id is not None:
        project = db.scalar(
            select(Project).where(Project.id == payload.project_id, Project.tenant_id == auth.tenant_id)
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
    assert_media_quota(db, auth.tenant_id, payload.bytes, settings.default_media_quota_bytes)
    asset = Asset(
        tenant_id=auth.tenant_id,
        project_id=payload.project_id,
        object_key="pending",
        bytes=payload.bytes,
        status="pending_upload",
        original_filename=payload.filename,
        declared_mime_type=payload.content_type,
        rights_json={"confirmed": True},
        source_json={"origin": "upload"},
    )
    db.add(asset)
    db.flush()
    asset.object_key = object_key(auth.tenant_id, asset.id)
    expires_at = int((datetime.now(UTC) + timedelta(seconds=settings.signed_url_ttl_seconds)).timestamp())
    upload_url = get_storage(settings).signed_upload_url(auth.tenant_id, asset.id, expires_at)
    record_audit(
        db,
        action="asset.upload_requested",
        target_type="asset",
        target_id=str(asset.id),
        tenant_id=auth.tenant_id,
        actor_id=auth.user.id,
    )
    db.commit()
    return {
        "id": str(asset.id),
        "upload_url": upload_url,
        "expires_at": expires_at,
        "status": asset.status,
    }


@router.api_route("/{asset_id}/content", methods=["PUT", "GET"])
async def asset_content(
    asset_id: UUID,
    request: Request,
    tenant_id: UUID,
    action: str,
    expires: int,
    signature: str,
    db: Session = Depends(get_session),
) -> Response:
    settings = get_settings()
    if settings.storage_backend != "local":
        raise HTTPException(status_code=404, detail="Direct object content is unavailable")
    if action not in {"upload", "download"}:
        raise HTTPException(status_code=403, detail="Signed URL is invalid")
    if not verify_object_token(
        settings,
        tenant_id=tenant_id,
        asset_id=asset_id,
        action=action,
        expires_at=expires,
        signature=signature,
    ):
        raise HTTPException(status_code=403, detail="Signed URL is invalid or expired")
    set_rls_context(db, user_id=None, tenant_id=tenant_id)
    asset = db.scalar(select(Asset).where(Asset.id == asset_id, Asset.tenant_id == tenant_id))
    if asset is None or asset.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Asset not found")
    storage = get_storage(settings)
    if request.method == "PUT":
        if action != "upload" or asset.status not in {"pending_upload", "quarantined"}:
            raise HTTPException(status_code=409, detail="Asset is not awaiting upload")
        data = await request.body()
        if len(data) > settings.max_upload_bytes:
            raise HTTPException(status_code=422, detail="File exceeds the maximum upload size")
        storage.put_bytes(asset.object_key, data, asset.declared_mime_type)
        asset.status = "quarantined"
        asset.bytes = len(data)
        db.commit()
        return Response(status_code=204)
    if action != "download" or asset.status != "ready":
        raise HTTPException(status_code=404, detail="Asset is not available for download")
    try:
        data = storage.get_bytes(asset.object_key)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail="Asset object is missing") from exc
    return Response(content=data, media_type=asset.mime_type or "application/octet-stream")


@router.post("/{asset_id}/complete")
def complete_upload(
    asset_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("assets.write")),
    db: Session = Depends(get_session),
) -> dict:
    settings = get_settings()
    asset = _get_asset(db, auth.tenant_id, asset_id)
    if asset.status not in {"pending_upload", "quarantined"}:
        raise HTTPException(status_code=409, detail="Asset cannot be completed from its current status")
    storage = get_storage(settings)
    try:
        data = storage.get_bytes(asset.object_key)
    except StorageError as exc:
        raise HTTPException(status_code=409, detail="Uploaded object was not found") from exc
    try:
        validated = validate_upload(
            data,
            declared_mime=asset.declared_mime_type,
            max_bytes=settings.max_upload_bytes,
        )
        assert_media_quota(
            db,
            auth.tenant_id,
            0,
            settings.default_media_quota_bytes,
        )
        if validated["bytes"] > asset.bytes:
            assert_media_quota(
                db,
                auth.tenant_id,
                validated["bytes"] - asset.bytes,
                settings.default_media_quota_bytes,
            )
    except MediaValidationError as exc:
        asset.status = "rejected"
        asset.rejection_reason = str(exc)
        record_audit(
            db,
            action="asset.rejected",
            target_type="asset",
            target_id=str(asset.id),
            tenant_id=auth.tenant_id,
            actor_id=auth.user.id,
            metadata={"reason": str(exc)},
        )
        db.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except HTTPException:
        asset.status = "rejected"
        asset.rejection_reason = "Media quota exceeded for this organization"
        db.commit()
        raise
    asset.mime_type = validated["mime_type"]
    asset.bytes = validated["bytes"]
    asset.sha256 = validated["sha256"]
    asset.source_json = {**asset.source_json, "probe": validated["metadata"]}
    asset.status = "ready"
    db.add(
        UsageEvent(
            tenant_id=auth.tenant_id,
            metric="media_bytes",
            quantity=asset.bytes,
            estimated=False,
            source_event_id=f"asset-complete:{asset.id}",
        )
    )
    record_audit(
        db,
        action="asset.ready",
        target_type="asset",
        target_id=str(asset.id),
        tenant_id=auth.tenant_id,
        actor_id=auth.user.id,
        metadata={"sha256": asset.sha256, "bytes": asset.bytes},
    )
    payload_out = _serialize(asset)
    db.commit()
    return payload_out


@router.get("")
def list_assets(
    auth: AuthContext = Depends(require_tenant_permission("assets.read")),
    db: Session = Depends(get_session),
) -> dict:
    assets = db.scalars(
        select(Asset)
        .where(Asset.tenant_id == auth.tenant_id, Asset.deleted_at.is_(None))
        .order_by(Asset.created_at.desc())
    ).all()
    return {"items": [_serialize(asset) for asset in assets]}


@router.get("/{asset_id}/download-url")
def download_url(
    asset_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("assets.read")),
    db: Session = Depends(get_session),
) -> dict:
    settings = get_settings()
    asset = _get_asset(db, auth.tenant_id, asset_id)
    if asset.status != "ready":
        raise HTTPException(status_code=409, detail="Asset is not ready for download")
    expires_at = int((datetime.now(UTC) + timedelta(seconds=settings.signed_url_ttl_seconds)).timestamp())
    url = get_storage(settings).signed_download_url(auth.tenant_id, asset.id, expires_at)
    return {"url": url, "expires_at": expires_at}


@router.delete("/{asset_id}")
def delete_asset(
    asset_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("assets.write")),
    db: Session = Depends(get_session),
) -> dict:
    asset = _get_asset(db, auth.tenant_id, asset_id)
    active_job = db.scalar(
        select(Job).where(
            Job.tenant_id == auth.tenant_id,
            Job.state.notin_(("SUCCEEDED", "FAILED", "CANCELED")),
            Job.payload_json["asset_id"].astext == str(asset.id),
        )
    )
    if active_job is not None:
        raise HTTPException(status_code=409, detail="Asset is attached to an active job")
    asset.status = "deleted"
    asset.deleted_at = datetime.now(UTC)
    record_audit(
        db,
        action="asset.deleted",
        target_type="asset",
        target_id=str(asset.id),
        tenant_id=auth.tenant_id,
        actor_id=auth.user.id,
    )
    db.commit()
    return {"status": "deleted"}
