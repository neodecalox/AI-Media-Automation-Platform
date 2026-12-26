from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from amap_api.audit import record_audit
from amap_api.config import Settings
from amap_api.db import set_rls_context
from amap_api.jobs import (
    ACTIVE_LEASE_STATES,
    _active_job_count,
    _concurrent_limit,
    _lease_until,
    _now,
    _require_fencing,
    record_job_event,
    serialize_job,
)
from amap_api.models import (
    Device,
    Gateway,
    GatewayCredential,
    GatewayEnrollment,
    Job,
    JobAttempt,
    OutboxEvent,
    ServicePrincipal,
    TenantEntitlement,
)
from amap_api.security import hash_token, new_token

ALLOWED_DEVICE_TASKS = {"device.get_health"}
ALLOWED_HEALTH_RESULT_KEYS = {
    "device_status",
    "source",
    "observed_at",
    "model",
    "os_version",
    "battery_percent",
    "adb_state",
}
SAFE_METADATA_KEYS = {"os_version", "model", "battery_percent", "connectivity", "adb_state"}
DEVICE_STATUSES = {"AVAILABLE", "BUSY", "OFFLINE", "UNAUTHORIZED", "REVOKED", "UNKNOWN"}


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def gateway_presence(gateway: Gateway, settings: Settings) -> str:
    if gateway.revoked_at is not None or gateway.status == "revoked":
        return "revoked"
    last_seen = _aware(gateway.last_seen)
    if last_seen is None:
        return "enrolled"
    if last_seen + timedelta(seconds=settings.gateway_offline_seconds) <= _now():
        return "offline"
    return "online"


def serialize_gateway(gateway: Gateway, settings: Settings, device_count: int = 0) -> dict:
    return {
        "id": str(gateway.id),
        "label": gateway.label,
        "status": gateway_presence(gateway, settings),
        "os": gateway.os_name,
        "agent_version": gateway.agent_version,
        "last_seen": gateway.last_seen.isoformat() if gateway.last_seen else None,
        "created_at": gateway.created_at.isoformat() if gateway.created_at else None,
        "device_count": device_count,
        "capabilities": gateway.capabilities_json,
    }


def serialize_device(device: Device) -> dict:
    status = "REVOKED" if device.revoked_at is not None else device.status
    return {
        "id": str(device.id),
        "gateway_id": str(device.gateway_id),
        "label": device.label,
        "kind": device.kind,
        "status": status,
        "capabilities": device.capabilities_json,
        "metadata": device.metadata_json,
        "last_seen": device.last_seen.isoformat() if device.last_seen else None,
        "authorized_at": device.authorized_at.isoformat() if device.authorized_at else None,
    }


def _gateway_quota(session: Session, tenant_id: UUID) -> int:
    entitlement = session.scalar(
        select(TenantEntitlement).where(
            TenantEntitlement.tenant_id == tenant_id,
            TenantEntitlement.module == "core",
        )
    )
    if entitlement is None:
        return 1
    return int(entitlement.quota_config.get("gateway_count", 1))


def _device_quota(session: Session, tenant_id: UUID) -> int:
    entitlement = session.scalar(
        select(TenantEntitlement).where(
            TenantEntitlement.tenant_id == tenant_id,
            TenantEntitlement.module == "core",
        )
    )
    if entitlement is None:
        return 5
    return int(entitlement.quota_config.get("device_count", 5))


def require_device_module(session: Session, tenant_id: UUID) -> None:
    entitlement = session.scalar(
        select(TenantEntitlement).where(
            TenantEntitlement.tenant_id == tenant_id,
            TenantEntitlement.module == "device",
        )
    )
    if entitlement is None or not entitlement.enabled:
        raise HTTPException(status_code=403, detail="Device module is not enabled")


def create_enrollment(
    session: Session,
    *,
    tenant_id: UUID,
    user_id: UUID,
    label: str,
    settings: Settings,
) -> dict:
    require_device_module(session, tenant_id)
    active = session.scalar(
        select(func.count()).select_from(Gateway).where(
            Gateway.tenant_id == tenant_id,
            Gateway.revoked_at.is_(None),
        )
    )
    if int(active or 0) >= _gateway_quota(session, tenant_id):
        raise HTTPException(status_code=409, detail="Gateway quota reached")
    raw = f"amap_enroll_{new_token()}"
    enrollment = GatewayEnrollment(
        tenant_id=tenant_id,
        token_hash=hash_token(raw),
        nonce=new_token(),
        label=label.strip() or "gateway",
        expires_at=_now() + timedelta(seconds=settings.enrollment_ttl_seconds),
        created_by=user_id,
    )
    session.add(enrollment)
    session.flush()
    record_audit(
        session,
        action="gateway.enrollment_created",
        target_type="gateway_enrollment",
        target_id=str(enrollment.id),
        tenant_id=tenant_id,
        actor_id=user_id,
        metadata={"label": enrollment.label},
    )
    return {
        "id": str(enrollment.id),
        "label": enrollment.label,
        "enrollment_token": raw,
        "expires_at": enrollment.expires_at.isoformat(),
    }


def enroll_gateway(
    session: Session,
    *,
    enrollment_token: str,
    label: str | None,
    os_name: str,
    agent_version: str,
    capabilities: list[str],
    settings: Settings,
) -> dict:
    set_rls_context(session, user_id=None, tenant_id=None, worker=True)
    enrollment = session.scalar(
        select(GatewayEnrollment).where(GatewayEnrollment.token_hash == hash_token(enrollment_token))
    )
    if enrollment is None:
        raise HTTPException(status_code=401, detail="Enrollment token is invalid")
    now = _now()
    if enrollment.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Enrollment token is revoked")
    if enrollment.used_at is not None:
        raise HTTPException(status_code=401, detail="Enrollment token was already used")
    expires_at = _aware(enrollment.expires_at)
    if expires_at is None or expires_at <= now:
        raise HTTPException(status_code=401, detail="Enrollment token expired")
    set_rls_context(session, user_id=None, tenant_id=enrollment.tenant_id, worker=True)
    require_device_module(session, enrollment.tenant_id)
    raw = f"amap_agent_{new_token()}"
    principal = ServicePrincipal(
        tenant_id=enrollment.tenant_id,
        kind="gateway",
        label=label or enrollment.label,
        token_hash=hash_token(raw),
        scopes=["agent.gateway"],
    )
    session.add(principal)
    session.flush()
    gateway = Gateway(
        tenant_id=enrollment.tenant_id,
        label=label or enrollment.label,
        identity_id=principal.id,
        status="enrolled",
        last_seen=now,
        agent_version=agent_version,
        os_name=os_name,
        capabilities_json={"tasks": capabilities},
    )
    session.add(gateway)
    session.flush()
    session.add(
        GatewayCredential(
            tenant_id=enrollment.tenant_id,
            gateway_id=gateway.id,
            token_hash=hash_token(raw),
            expires_at=now + timedelta(seconds=settings.gateway_credential_ttl_seconds),
        )
    )
    enrollment.used_at = now
    record_audit(
        session,
        action="gateway.enrolled",
        target_type="gateway",
        target_id=str(gateway.id),
        tenant_id=enrollment.tenant_id,
        metadata={"os": os_name, "agent_version": agent_version},
    )
    return {
        "gateway_id": str(gateway.id),
        "tenant_id": str(enrollment.tenant_id),
        "credential": raw,
        "label": gateway.label,
    }


def gateway_for_principal(session: Session, principal_id: UUID) -> Gateway:
    gateway = session.scalar(select(Gateway).where(Gateway.identity_id == principal_id))
    if gateway is None:
        raise HTTPException(status_code=401, detail="Gateway identity is not enrolled")
    if gateway.revoked_at is not None or gateway.status == "revoked":
        raise HTTPException(status_code=401, detail="Gateway credential revoked")
    credential = session.scalar(
        select(GatewayCredential)
        .where(
            GatewayCredential.gateway_id == gateway.id,
            GatewayCredential.revoked_at.is_(None),
        )
        .order_by(GatewayCredential.created_at.desc())
    )
    if credential is None:
        raise HTTPException(status_code=401, detail="Gateway credential revoked")
    expires_at = _aware(credential.expires_at)
    if expires_at is not None and expires_at <= _now():
        raise HTTPException(status_code=401, detail="Gateway credential expired")
    return gateway


def heartbeat_gateway(
    session: Session,
    gateway: Gateway,
    *,
    os_name: str | None,
    agent_version: str | None,
) -> dict:
    gateway.last_seen = _now()
    gateway.status = "online"
    if os_name:
        gateway.os_name = os_name
    if agent_version:
        gateway.agent_version = agent_version
    return {"gateway_id": str(gateway.id), "status": "online", "server_time": _now().isoformat()}


def report_inventory(session: Session, gateway: Gateway, devices: list[dict]) -> dict:
    now = _now()
    seen_hashes: set[str] = set()
    current_count = session.scalar(
        select(func.count()).select_from(Device).where(
            Device.tenant_id == gateway.tenant_id,
            Device.revoked_at.is_(None),
        )
    )
    for item in devices:
        identifier = str(item.get("device_identifier") or "").strip()
        if not identifier:
            raise HTTPException(status_code=422, detail="device_identifier is required")
        identifier_hash = hash_token(identifier)
        seen_hashes.add(identifier_hash)
        status = str(item.get("status") or "UNKNOWN").upper()
        if status not in DEVICE_STATUSES:
            raise HTTPException(status_code=422, detail="Unsupported device status")
        metadata = {
            key: value
            for key, value in dict(item.get("metadata") or {}).items()
            if key in SAFE_METADATA_KEYS
        }
        capabilities = {"tasks": [task for task in item.get("capabilities") or [] if task in ALLOWED_DEVICE_TASKS]}
        kind = str(item.get("kind") or "android")
        if kind not in {"android", "simulator"}:
            raise HTTPException(status_code=422, detail="Unsupported device kind")
        device = session.scalar(
            select(Device).where(
                Device.gateway_id == gateway.id,
                Device.device_identifier_hash == identifier_hash,
            )
        )
        if device is None:
            if int(current_count or 0) >= _device_quota(session, gateway.tenant_id):
                raise HTTPException(status_code=409, detail="Device quota reached")
            device = Device(
                tenant_id=gateway.tenant_id,
                gateway_id=gateway.id,
                device_identifier_hash=identifier_hash,
                label=str(item.get("label") or identifier)[:80],
                kind=kind,
            )
            session.add(device)
            current_count = int(current_count or 0) + 1
        if device.revoked_at is not None:
            device.status = "REVOKED"
            continue
        device.label = str(item.get("label") or device.label)[:80]
        device.kind = kind
        device.capabilities_json = capabilities
        device.metadata_json = metadata
        device.status = status
        device.last_seen = now
        if status == "UNAUTHORIZED":
            device.authorized_at = None
        elif status in {"AVAILABLE", "BUSY"} and device.authorized_at is None:
            device.authorized_at = now
    existing = session.scalars(select(Device).where(Device.gateway_id == gateway.id)).all()
    for device in existing:
        if device.device_identifier_hash not in seen_hashes and device.revoked_at is None:
            device.status = "OFFLINE"
    gateway.last_seen = now
    session.flush()
    items = session.scalars(select(Device).where(Device.gateway_id == gateway.id)).all()
    return {"items": [serialize_device(device) for device in items]}


def submit_health_job(
    session: Session,
    *,
    tenant_id: UUID,
    user_id: UUID,
    device_id: UUID,
    payload: dict,
    idempotency_key: str,
) -> Job:
    require_device_module(session, tenant_id)
    if not idempotency_key.strip():
        raise HTTPException(status_code=422, detail="Idempotency-Key is required")
    existing = session.scalar(
        select(Job).where(Job.tenant_id == tenant_id, Job.idempotency_key == idempotency_key)
    )
    if existing is not None:
        return existing
    if payload:
        raise HTTPException(status_code=422, detail="device.get_health does not accept parameters")
    device = session.scalar(select(Device).where(Device.id == device_id, Device.tenant_id == tenant_id))
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    gateway = session.get(Gateway, device.gateway_id)
    if gateway is None or gateway.tenant_id != tenant_id or gateway.revoked_at is not None:
        raise HTTPException(status_code=409, detail="Gateway is not available")
    if device.revoked_at is not None or device.status in {"UNAUTHORIZED", "REVOKED"}:
        raise HTTPException(status_code=409, detail="Device is not authorized")
    if device.status not in {"AVAILABLE", "BUSY"}:
        raise HTTPException(status_code=409, detail="Device is not available")
    if "device.get_health" not in (device.capabilities_json or {}).get("tasks", []):
        raise HTTPException(status_code=409, detail="Device does not support get_health")
    job = Job(
        tenant_id=tenant_id,
        type="device.get_health",
        target_kind="device",
        target_id=device.id,
        state="QUEUED",
        payload_json={"device_id": str(device.id), "gateway_id": str(gateway.id)},
        idempotency_key=idempotency_key,
        created_by=user_id,
    )
    session.add(job)
    session.flush()
    session.add(
        OutboxEvent(
            tenant_id=tenant_id,
            event_type="job.queued",
            payload_json={"job_id": str(job.id), "type": job.type},
        )
    )
    record_job_event(session, job, "job.submitted", progress=0)
    record_audit(
        session,
        action="job.submitted",
        target_type="job",
        target_id=str(job.id),
        tenant_id=tenant_id,
        actor_id=user_id,
        metadata={"type": job.type, "device_id": str(device.id)},
    )
    return job


def claim_gateway_job(session: Session, settings: Settings, gateway: Gateway) -> dict:
    now = _now()
    device_ids = [
        device.id
        for device in session.scalars(
            select(Device).where(
                Device.gateway_id == gateway.id,
                Device.revoked_at.is_(None),
                Device.status.in_(("AVAILABLE", "BUSY")),
            )
        ).all()
        if device.authorized_at is not None
    ]
    if not device_ids:
        raise HTTPException(status_code=409, detail="No claimable job is available")
    candidates = session.scalars(
        select(Job)
        .where(
            Job.tenant_id == gateway.tenant_id,
            Job.state.in_(("QUEUED", "WAITING_RETRY")),
            Job.target_kind == "device",
            Job.target_id.in_(device_ids),
            (Job.not_before.is_(None)) | (Job.not_before <= now),
        )
        .order_by(Job.priority.asc(), Job.created_at.asc())
        .with_for_update(skip_locked=True)
        .limit(20)
    ).all()
    job = None
    for candidate in candidates:
        if _active_job_count(session, candidate.tenant_id) >= _concurrent_limit(session, candidate.tenant_id):
            continue
        job = candidate
        break
    if job is None:
        raise HTTPException(status_code=409, detail="No claimable job is available")
    if job.type not in ALLOWED_DEVICE_TASKS:
        job.state = "FAILED"
        job.error_category = "task_not_allowlisted"
        job.error_message = "Task is not allowlisted"
        job.version += 1
        record_job_event(session, job, "job.failed", payload={"reason": "task_not_allowlisted"})
        raise HTTPException(status_code=409, detail="Task is not allowlisted")
    job.attempt_count += 1
    job.fencing_token += 1
    job.state = "ASSIGNED"
    job.progress = 0
    job.version += 1
    job.updated_at = now
    attempt = JobAttempt(
        tenant_id=job.tenant_id,
        job_id=job.id,
        attempt_no=job.attempt_count,
        executor_id=str(gateway.id),
        fencing_token=job.fencing_token,
        lease_until=_lease_until(settings),
        state="ASSIGNED",
    )
    session.add(attempt)
    record_job_event(session, job, "job.claimed", payload={"attempt": job.attempt_count})
    record_audit(
        session,
        action="job.claimed",
        target_type="job",
        target_id=str(job.id),
        tenant_id=job.tenant_id,
        metadata={"gateway_id": str(gateway.id), "fencing_token": job.fencing_token},
    )
    session.flush()
    return {
        "job_id": str(job.id),
        "type": job.type,
        "state": job.state,
        "fencing_token": job.fencing_token,
        "attempt": job.attempt_count,
        "lease_until": attempt.lease_until.isoformat(),
        "cancel_requested": job.cancel_requested_at is not None,
        "target_id": str(job.target_id) if job.target_id else None,
        "payload": job.payload_json,
    }


def _gateway_job(session: Session, gateway: Gateway, job_id: UUID) -> Job:
    job = session.scalar(select(Job).where(Job.id == job_id, Job.tenant_id == gateway.tenant_id))
    if job is None or job.target_kind != "device":
        raise HTTPException(status_code=404, detail="Job not found")
    if str(job.payload_json.get("gateway_id")) != str(gateway.id):
        raise HTTPException(status_code=404, detail="Job not found")
    return job


def start_gateway_job(session: Session, settings: Settings, gateway: Gateway, job_id: UUID, fencing_token: int) -> dict:
    job = _gateway_job(session, gateway, job_id)
    attempt = _require_fencing(session, job, fencing_token)
    if job.cancel_requested_at is not None:
        return {"state": job.state, "cancel_requested": True, "fencing_token": job.fencing_token}
    job.state = "RUNNING"
    job.progress = max(job.progress, 1)
    job.version += 1
    job.updated_at = _now()
    attempt.state = "RUNNING"
    attempt.started_at = attempt.started_at or _now()
    attempt.lease_until = _lease_until(settings)
    record_job_event(session, job, "job.started", progress=job.progress)
    return {"state": job.state, "cancel_requested": False, "fencing_token": job.fencing_token}


def progress_gateway_job(
    session: Session,
    settings: Settings,
    gateway: Gateway,
    job_id: UUID,
    fencing_token: int,
    progress: int | None,
) -> dict:
    job = _gateway_job(session, gateway, job_id)
    attempt = _require_fencing(session, job, fencing_token)
    attempt.lease_until = _lease_until(settings)
    if progress is not None:
        job.progress = max(0, min(100, progress))
        record_job_event(session, job, "job.progress", progress=job.progress)
    job.updated_at = _now()
    return {
        "state": job.state,
        "cancel_requested": job.cancel_requested_at is not None,
        "fencing_token": job.fencing_token,
        "progress": job.progress,
    }


def _validate_health_result(result: dict) -> dict:
    extra = set(result) - ALLOWED_HEALTH_RESULT_KEYS
    if extra:
        raise HTTPException(status_code=422, detail="Result contains unsupported fields")
    status = str(result.get("device_status") or "")
    if status not in DEVICE_STATUSES:
        raise HTTPException(status_code=422, detail="Result device_status is invalid")
    if "battery_percent" in result and result["battery_percent"] is not None:
        battery = result["battery_percent"]
        if not isinstance(battery, int) or battery < 0 or battery > 100:
            raise HTTPException(status_code=422, detail="battery_percent must be an observed integer 0-100")
    return {key: result[key] for key in result if key in ALLOWED_HEALTH_RESULT_KEYS}


def complete_gateway_job(
    session: Session,
    gateway: Gateway,
    job_id: UUID,
    fencing_token: int,
    result: dict,
) -> dict:
    job = _gateway_job(session, gateway, job_id)
    if job.state == "SUCCEEDED":
        return serialize_job(session, job)
    attempt = _require_fencing(session, job, fencing_token)
    if job.cancel_requested_at is not None:
        raise HTTPException(status_code=409, detail="Cancellation was requested")
    job.result_json = _validate_health_result(result)
    job.state = "SUCCEEDED"
    job.progress = 100
    job.version += 1
    job.updated_at = _now()
    attempt.state = "SUCCEEDED"
    attempt.finished_at = _now()
    record_job_event(session, job, "job.succeeded", progress=100, payload={"result": job.result_json})
    record_audit(
        session,
        action="job.succeeded",
        target_type="job",
        target_id=str(job.id),
        tenant_id=job.tenant_id,
        metadata={"type": job.type},
    )
    session.flush()
    return serialize_job(session, job)


def fail_gateway_job(
    session: Session,
    settings: Settings,
    gateway: Gateway,
    job_id: UUID,
    fencing_token: int,
    error_code: str,
    retryable: bool,
) -> dict:
    from amap_api.jobs import fail_job

    job = _gateway_job(session, gateway, job_id)
    _require_fencing(session, job, fencing_token)
    return fail_job(session, settings, job_id, fencing_token, error_code, retryable)


def reconcile_gateway(session: Session, gateway: Gateway) -> dict:
    jobs = session.scalars(
        select(Job).where(
            Job.tenant_id == gateway.tenant_id,
            Job.target_kind == "device",
            Job.state.in_(tuple(ACTIVE_LEASE_STATES)),
        )
    ).all()
    owned = []
    for job in jobs:
        if str(job.payload_json.get("gateway_id")) != str(gateway.id):
            continue
        owned.append(
            {
                "job_id": str(job.id),
                "state": job.state,
                "fencing_token": job.fencing_token,
                "lease_active": True,
            }
        )
    return {"items": owned}


def rotate_credential(session: Session, gateway: Gateway, principal: ServicePrincipal, settings: Settings) -> dict:
    now = _now()
    credentials = session.scalars(
        select(GatewayCredential).where(
            GatewayCredential.gateway_id == gateway.id,
            GatewayCredential.revoked_at.is_(None),
        )
    ).all()
    for credential in credentials:
        credential.revoked_at = now
    raw = f"amap_agent_{new_token()}"
    principal.token_hash = hash_token(raw)
    session.add(
        GatewayCredential(
            tenant_id=gateway.tenant_id,
            gateway_id=gateway.id,
            token_hash=hash_token(raw),
            expires_at=now + timedelta(seconds=settings.gateway_credential_ttl_seconds),
        )
    )
    record_audit(
        session,
        action="gateway.credential_rotated",
        target_type="gateway",
        target_id=str(gateway.id),
        tenant_id=gateway.tenant_id,
    )
    return {"gateway_id": str(gateway.id), "credential": raw}


def revoke_gateway(session: Session, gateway: Gateway, actor_id: UUID) -> Gateway:
    now = _now()
    gateway.status = "revoked"
    gateway.revoked_at = now
    principal = session.get(ServicePrincipal, gateway.identity_id)
    if principal is not None:
        principal.status = "revoked"
        principal.revoked_at = now
    credentials = session.scalars(
        select(GatewayCredential).where(GatewayCredential.gateway_id == gateway.id)
    ).all()
    for credential in credentials:
        credential.revoked_at = credential.revoked_at or now
    devices = session.scalars(select(Device).where(Device.gateway_id == gateway.id)).all()
    for device in devices:
        device.status = "REVOKED"
        device.revoked_at = device.revoked_at or now
    jobs = session.scalars(
        select(Job).where(
            Job.tenant_id == gateway.tenant_id,
            Job.target_kind == "device",
            Job.state.notin_(("SUCCEEDED", "FAILED", "CANCELED")),
        )
    ).all()
    for job in jobs:
        if str(job.payload_json.get("gateway_id")) != str(gateway.id):
            continue
        job.state = "FAILED"
        job.error_category = "gateway_revoked"
        job.error_message = "Gateway was revoked"
        job.version += 1
        record_job_event(session, job, "job.failed", payload={"reason": "gateway_revoked"})
    record_audit(
        session,
        action="gateway.revoked",
        target_type="gateway",
        target_id=str(gateway.id),
        tenant_id=gateway.tenant_id,
        actor_id=actor_id,
    )
    return gateway


def revoke_device(session: Session, device: Device, actor_id: UUID) -> Device:
    device.status = "REVOKED"
    device.revoked_at = _now()
    record_audit(
        session,
        action="device.revoked",
        target_type="device",
        target_id=str(device.id),
        tenant_id=device.tenant_id,
        actor_id=actor_id,
    )
    return device
