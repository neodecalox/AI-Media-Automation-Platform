from uuid import UUID

from sqlalchemy.orm import Session

from amap_api.models import AuditEvent


def record_audit(
    session: Session,
    *,
    action: str,
    target_type: str,
    target_id: str | None = None,
    tenant_id: UUID | None = None,
    actor_id: UUID | None = None,
    metadata: dict | None = None,
) -> None:
    session.add(
        AuditEvent(
            tenant_id=tenant_id,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            safe_metadata_json=metadata or {},
        )
    )
