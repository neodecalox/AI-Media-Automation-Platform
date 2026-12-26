from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from amap_api.models import Asset, TenantEntitlement


def media_quota_bytes(session: Session, tenant_id: UUID, default_quota: int) -> int:
    entitlement = session.scalar(
        select(TenantEntitlement).where(
            TenantEntitlement.tenant_id == tenant_id,
            TenantEntitlement.module == "core",
        )
    )
    if entitlement is None:
        return default_quota
    return int(entitlement.quota_config.get("media_bytes", default_quota))


def used_media_bytes(session: Session, tenant_id: UUID) -> int:
    total = session.scalar(
        select(func.coalesce(func.sum(Asset.bytes), 0)).where(
            Asset.tenant_id == tenant_id,
            Asset.deleted_at.is_(None),
            Asset.status.in_(("pending_upload", "quarantined", "ready")),
        )
    )
    return int(total or 0)


def assert_media_quota(session: Session, tenant_id: UUID, incoming_bytes: int, default_quota: int) -> None:
    quota = media_quota_bytes(session, tenant_id, default_quota)
    used = used_media_bytes(session, tenant_id)
    if used + incoming_bytes > quota:
        raise HTTPException(
            status_code=429,
            detail="Media quota exceeded for this organization",
        )
