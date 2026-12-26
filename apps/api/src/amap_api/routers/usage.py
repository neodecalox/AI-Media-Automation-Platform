from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from amap_api.config import get_settings
from amap_api.db import get_session
from amap_api.deps import AuthContext, require_tenant_permission
from amap_api.models import AuditEvent, UsageEvent
from amap_api.quotas import media_quota_bytes, used_media_bytes

router = APIRouter(prefix="/api/v1", tags=["usage"])


@router.get("/usage")
def get_usage(
    auth: AuthContext = Depends(require_tenant_permission("usage.read")),
    db: Session = Depends(get_session),
) -> dict:
    settings = get_settings()
    rows = db.execute(
        select(UsageEvent.metric, func.coalesce(func.sum(UsageEvent.quantity), 0))
        .where(UsageEvent.tenant_id == auth.tenant_id, UsageEvent.estimated.is_(False))
        .group_by(UsageEvent.metric)
    ).all()
    return {
        "quota": {
            "media_bytes": media_quota_bytes(db, auth.tenant_id, settings.default_media_quota_bytes),
        },
        "used": {
            "media_bytes": used_media_bytes(db, auth.tenant_id),
        },
        "ledger": [{"metric": metric, "quantity": int(quantity)} for metric, quantity in rows],
    }


@router.get("/audit-events")
def list_audit_events(
    auth: AuthContext = Depends(require_tenant_permission("audit.read")),
    db: Session = Depends(get_session),
) -> dict:
    events = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.tenant_id == auth.tenant_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(100)
    ).all()
    return {
        "items": [
            {
                "id": str(event.id),
                "action": event.action,
                "target_type": event.target_type,
                "target_id": event.target_id,
                "created_at": event.created_at.isoformat() if event.created_at else None,
            }
            for event in events
        ]
    }
