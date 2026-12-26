from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from amap_api.audit import record_audit
from amap_api.config import Settings
from amap_api.db import set_rls_context
from amap_api.media import MediaValidationError, validate_upload
from amap_api.models import (
    Asset,
    Job,
    JobAttempt,
    JobEvent,
    JobOutput,
    OutboxEvent,
    TenantEntitlement,
    UsageEvent,
    Workflow,
    WorkflowRun,
    WorkflowVersion,
)
from amap_api.quotas import assert_media_quota
from amap_api.storage import StorageError, get_storage, object_key

TERMINAL_STATES = {"SUCCEEDED", "FAILED", "CANCELED"}
ACTIVE_LEASE_STATES = {"ASSIGNED", "RUNNING"}
CLIP_WORKFLOW_VERSION_ID = UUID("00000000-0000-4000-8000-000000000102")
ALLOWED_RATIOS = {"16:9", "9:16", "1:1", "4:5"}


def serialize_job(session: Session, job: Job) -> dict:
    outputs = session.scalars(select(JobOutput.asset_id).where(JobOutput.job_id == job.id)).all()
    return {
        "id": str(job.id),
        "run_id": str(job.run_id) if job.run_id else None,
        "type": job.type,
        "state": job.state,
        "progress": job.progress,
        "priority": job.priority,
        "attempt_count": job.attempt_count,
        "fencing_token": job.fencing_token,
        "cancel_requested_at": job.cancel_requested_at.isoformat() if job.cancel_requested_at else None,
        "error_category": job.error_category,
        "error_message": job.error_message,
        "payload": job.payload_json,
        "result": job.result_json,
        "target_kind": job.target_kind,
        "target_id": str(job.target_id) if job.target_id else None,
        "output_asset_ids": [str(asset_id) for asset_id in outputs],
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
    }


def record_job_event(
    session: Session,
    job: Job,
    event_type: str,
    *,
    progress: int | None = None,
    payload: dict | None = None,
) -> None:
    session.add(
        JobEvent(
            tenant_id=job.tenant_id,
            job_id=job.id,
            event_type=event_type,
            progress=progress,
            safe_payload_json=payload or {},
        )
    )


def _now() -> datetime:
    return datetime.now(UTC)


def _lease_until(settings: Settings) -> datetime:
    return _now() + timedelta(seconds=settings.job_lease_seconds)


def _active_attempt(session: Session, job: Job) -> JobAttempt | None:
    return session.scalar(
        select(JobAttempt)
        .where(
            JobAttempt.job_id == job.id,
            JobAttempt.fencing_token == job.fencing_token,
            JobAttempt.state.in_(tuple(ACTIVE_LEASE_STATES)),
        )
        .order_by(JobAttempt.attempt_no.desc())
    )


def _require_fencing(session: Session, job: Job, fencing_token: int) -> JobAttempt:
    if job.fencing_token != fencing_token:
        raise HTTPException(status_code=409, detail="Fencing token is stale")
    attempt = _active_attempt(session, job)
    if attempt is None or attempt.lease_until <= _now():
        raise HTTPException(status_code=409, detail="Job lease is not active")
    return attempt


def _concurrent_limit(session: Session, tenant_id: UUID) -> int:
    entitlement = session.scalar(
        select(TenantEntitlement).where(
            TenantEntitlement.tenant_id == tenant_id,
            TenantEntitlement.module == "core",
        )
    )
    if entitlement is None:
        return 2
    return int(entitlement.quota_config.get("concurrent_jobs", 2))


def _active_job_count(session: Session, tenant_id: UUID) -> int:
    total = session.scalar(
        select(func.count()).select_from(Job).where(
            Job.tenant_id == tenant_id,
            Job.state.in_(tuple(ACTIVE_LEASE_STATES)),
        )
    )
    return int(total or 0)


def submit_trim_job(
    session: Session,
    *,
    tenant_id: UUID,
    user_id: UUID,
    asset_id: UUID,
    start_seconds: float,
    end_seconds: float,
    aspect_ratio: str,
    idempotency_key: str,
    project_id: UUID | None = None,
    settings: Settings,
) -> Job:
    if not idempotency_key.strip():
        raise HTTPException(status_code=422, detail="Idempotency-Key is required")
    existing = session.scalar(
        select(Job).where(Job.tenant_id == tenant_id, Job.idempotency_key == idempotency_key)
    )
    if existing is not None:
        return existing
    if aspect_ratio not in ALLOWED_RATIOS:
        raise HTTPException(status_code=422, detail="Unsupported output aspect ratio")
    if start_seconds < 0 or end_seconds <= start_seconds:
        raise HTTPException(status_code=422, detail="Trim range is invalid")
    asset = session.scalar(
        select(Asset).where(
            Asset.id == asset_id,
            Asset.tenant_id == tenant_id,
            Asset.deleted_at.is_(None),
        )
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    if asset.status != "ready" or not (asset.mime_type or "").startswith("video/"):
        raise HTTPException(status_code=422, detail="Trim jobs require a ready video asset")
    duration = float((asset.source_json or {}).get("probe", {}).get("duration_seconds") or 0)
    if duration and end_seconds > duration + 0.05:
        raise HTTPException(status_code=422, detail="Trim end exceeds the source duration")

    version = session.get(WorkflowVersion, CLIP_WORKFLOW_VERSION_ID)
    if version is None:
        raise HTTPException(status_code=503, detail="Clip workflow template is unavailable")
    run = WorkflowRun(
        tenant_id=tenant_id,
        project_id=project_id or asset.project_id,
        workflow_version_id=version.id,
        state="QUEUED",
        created_by=user_id,
    )
    session.add(run)
    session.flush()
    job = Job(
        tenant_id=tenant_id,
        run_id=run.id,
        type="clip.trim_render",
        target_kind="cpu",
        state="QUEUED",
        payload_json={
            "asset_id": str(asset.id),
            "start_seconds": start_seconds,
            "end_seconds": end_seconds,
            "aspect_ratio": aspect_ratio,
            "workflow_version": version.version,
        },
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
        metadata={"type": job.type, "idempotency_key": idempotency_key},
    )
    return job


def claim_job(session: Session, settings: Settings, executor_id: str) -> dict:
    set_rls_context(session, user_id=None, tenant_id=None, worker=True)
    now = _now()
    candidates = session.scalars(
        select(Job)
        .where(
            Job.state.in_(("QUEUED", "WAITING_RETRY")),
            Job.target_kind == "cpu",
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

    set_rls_context(session, user_id=None, tenant_id=job.tenant_id, worker=True)
    input_asset = session.get(Asset, UUID(job.payload_json["asset_id"]))
    if input_asset is None or input_asset.status != "ready":
        job.state = "FAILED"
        job.error_category = "input_missing"
        job.error_message = "Input asset is not available"
        job.version += 1
        record_job_event(session, job, "job.failed", payload={"reason": "input_missing"})
        raise HTTPException(status_code=409, detail="Input asset is not available")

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
        executor_id=executor_id,
        fencing_token=job.fencing_token,
        lease_until=_lease_until(settings),
        state="ASSIGNED",
    )
    session.add(attempt)

    output = Asset(
        id=uuid4(),
        tenant_id=job.tenant_id,
        project_id=input_asset.project_id,
        object_key="pending",
        bytes=0,
        status="pending_upload",
        original_filename=f"{job.id}-trim.mp4",
        declared_mime_type="video/mp4",
        rights_json=input_asset.rights_json,
        source_json={
            "origin": "job",
            "job_id": str(job.id),
            "input_asset_id": str(input_asset.id),
            "workflow_version": job.payload_json.get("workflow_version"),
        },
    )
    session.add(output)
    session.flush()
    output.object_key = object_key(job.tenant_id, output.id)
    record_job_event(session, job, "job.claimed", payload={"attempt": job.attempt_count})
    record_audit(
        session,
        action="job.claimed",
        target_type="job",
        target_id=str(job.id),
        tenant_id=job.tenant_id,
        metadata={"fencing_token": job.fencing_token, "attempt": job.attempt_count},
    )
    expires_at = int((_now() + timedelta(seconds=settings.signed_url_ttl_seconds)).timestamp())
    storage = get_storage(settings)
    return {
        "job_id": str(job.id),
        "state": job.state,
        "fencing_token": job.fencing_token,
        "attempt": job.attempt_count,
        "lease_until": attempt.lease_until.isoformat(),
        "cancel_requested": job.cancel_requested_at is not None,
        "payload": job.payload_json,
        "input_asset_id": str(input_asset.id),
        "output_asset_id": str(output.id),
        "input_download_url": storage.signed_download_url(job.tenant_id, input_asset.id, expires_at),
        "output_upload_url": storage.signed_upload_url(job.tenant_id, output.id, expires_at),
    }


def start_job(session: Session, settings: Settings, job_id: UUID, fencing_token: int) -> dict:
    set_rls_context(session, user_id=None, tenant_id=None, worker=True)
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    set_rls_context(session, user_id=None, tenant_id=job.tenant_id, worker=True)
    attempt = _require_fencing(session, job, fencing_token)
    if job.cancel_requested_at is not None:
        return {"state": job.state, "cancel_requested": True, "fencing_token": job.fencing_token}
    if job.state not in ACTIVE_LEASE_STATES:
        raise HTTPException(status_code=409, detail="Job cannot start from its current state")
    job.state = "RUNNING"
    job.progress = max(job.progress, 1)
    job.version += 1
    job.updated_at = _now()
    attempt.state = "RUNNING"
    attempt.started_at = attempt.started_at or _now()
    attempt.lease_until = _lease_until(settings)
    record_job_event(session, job, "job.started", progress=job.progress)
    return {"state": job.state, "cancel_requested": False, "fencing_token": job.fencing_token}


def heartbeat_job(
    session: Session,
    settings: Settings,
    job_id: UUID,
    fencing_token: int,
    progress: int | None = None,
) -> dict:
    set_rls_context(session, user_id=None, tenant_id=None, worker=True)
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    set_rls_context(session, user_id=None, tenant_id=job.tenant_id, worker=True)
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


def complete_job(
    session: Session,
    settings: Settings,
    job_id: UUID,
    fencing_token: int,
    output_asset_id: UUID,
) -> dict:
    set_rls_context(session, user_id=None, tenant_id=None, worker=True)
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    set_rls_context(session, user_id=None, tenant_id=job.tenant_id, worker=True)
    if job.state == "SUCCEEDED":
        return serialize_job(session, job)
    attempt = _require_fencing(session, job, fencing_token)
    if job.cancel_requested_at is not None:
        raise HTTPException(status_code=409, detail="Cancellation was requested")
    asset = session.scalar(
        select(Asset).where(Asset.id == output_asset_id, Asset.tenant_id == job.tenant_id)
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Output asset not found")
    storage = get_storage(settings)
    try:
        data = storage.get_bytes(asset.object_key)
    except StorageError as exc:
        raise HTTPException(status_code=409, detail="Rendered object was not found") from exc
    try:
        validated = validate_upload(data, declared_mime="video/mp4", max_bytes=settings.max_upload_bytes)
        assert_media_quota(session, job.tenant_id, validated["bytes"], settings.default_media_quota_bytes)
    except MediaValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    asset.mime_type = validated["mime_type"]
    asset.bytes = validated["bytes"]
    asset.sha256 = validated["sha256"]
    asset.source_json = {**asset.source_json, "probe": validated["metadata"]}
    asset.status = "ready"
    existing_output = session.scalar(
        select(JobOutput).where(JobOutput.job_id == job.id, JobOutput.asset_id == asset.id)
    )
    if existing_output is None:
        session.add(JobOutput(job_id=job.id, asset_id=asset.id, tenant_id=job.tenant_id, output_role="render"))
    existing_usage = session.scalar(
        select(UsageEvent).where(
            UsageEvent.tenant_id == job.tenant_id,
            UsageEvent.source_event_id == f"job-succeeded:{job.id}",
            UsageEvent.metric == "job_render",
        )
    )
    if existing_usage is None:
        session.add(
            UsageEvent(
                tenant_id=job.tenant_id,
                job_id=job.id,
                metric="job_render",
                quantity=1,
                estimated=False,
                source_event_id=f"job-succeeded:{job.id}",
            )
        )
        session.add(
            UsageEvent(
                tenant_id=job.tenant_id,
                job_id=job.id,
                metric="media_bytes",
                quantity=asset.bytes,
                estimated=False,
                source_event_id=f"job-output:{asset.id}",
            )
        )
    job.state = "SUCCEEDED"
    job.progress = 100
    job.version += 1
    job.updated_at = _now()
    attempt.state = "SUCCEEDED"
    attempt.finished_at = _now()
    if job.run_id:
        run = session.get(WorkflowRun, job.run_id)
        if run is not None:
            run.state = "SUCCEEDED"
            run.updated_at = _now()
    record_job_event(session, job, "job.succeeded", progress=100, payload={"output_asset_id": str(asset.id)})
    record_audit(
        session,
        action="job.succeeded",
        target_type="job",
        target_id=str(job.id),
        tenant_id=job.tenant_id,
        metadata={"output_asset_id": str(asset.id)},
    )
    session.flush()
    return serialize_job(session, job)


def fail_job(
    session: Session,
    settings: Settings,
    job_id: UUID,
    fencing_token: int,
    error_code: str,
    retryable: bool,
) -> dict:
    set_rls_context(session, user_id=None, tenant_id=None, worker=True)
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    set_rls_context(session, user_id=None, tenant_id=job.tenant_id, worker=True)
    attempt = _require_fencing(session, job, fencing_token)
    attempt.state = "FAILED"
    attempt.finished_at = _now()
    attempt.error_code = error_code
    if retryable and job.attempt_count < settings.job_max_attempts:
        delay = min(60, 2 ** job.attempt_count)
        job.state = "WAITING_RETRY"
        job.not_before = _now() + timedelta(seconds=delay)
        job.error_category = error_code
        record_job_event(session, job, "job.retry_scheduled", payload={"error_code": error_code})
    else:
        job.state = "FAILED"
        job.error_category = error_code
        job.error_message = "Worker reported a terminal failure"
        record_job_event(session, job, "job.failed", payload={"error_code": error_code})
        record_audit(
            session,
            action="job.failed",
            target_type="job",
            target_id=str(job.id),
            tenant_id=job.tenant_id,
            metadata={"error_code": error_code},
        )
    job.version += 1
    job.updated_at = _now()
    return serialize_job(session, job)


def cancel_job(session: Session, job: Job, actor_id: UUID) -> Job:
    if job.state in TERMINAL_STATES:
        raise HTTPException(status_code=409, detail="Job is already terminal")
    now = _now()
    if job.state in {"QUEUED", "WAITING_RETRY"}:
        job.state = "CANCELED"
        job.cancel_requested_at = now
        job.version += 1
        job.updated_at = now
        if job.run_id:
            run = session.get(WorkflowRun, job.run_id)
            if run is not None:
                run.state = "CANCELED"
        record_job_event(session, job, "job.canceled")
        record_audit(
            session,
            action="job.canceled",
            target_type="job",
            target_id=str(job.id),
            tenant_id=job.tenant_id,
            actor_id=actor_id,
        )
        return job
    job.cancel_requested_at = now
    job.version += 1
    job.updated_at = now
    record_job_event(session, job, "job.cancel_requested")
    record_audit(
        session,
        action="job.cancel_requested",
        target_type="job",
        target_id=str(job.id),
        tenant_id=job.tenant_id,
        actor_id=actor_id,
    )
    return job


def ack_cancel(session: Session, job_id: UUID, fencing_token: int) -> dict:
    set_rls_context(session, user_id=None, tenant_id=None, worker=True)
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    set_rls_context(session, user_id=None, tenant_id=job.tenant_id, worker=True)
    if job.state == "CANCELED":
        return serialize_job(session, job)
    attempt = _require_fencing(session, job, fencing_token)
    if job.cancel_requested_at is None:
        raise HTTPException(status_code=409, detail="Cancellation was not requested")
    job.state = "CANCELED"
    job.version += 1
    job.updated_at = _now()
    attempt.state = "CANCELED"
    attempt.finished_at = _now()
    if job.run_id:
        run = session.get(WorkflowRun, job.run_id)
        if run is not None:
            run.state = "CANCELED"
    record_job_event(session, job, "job.canceled")
    record_audit(
        session,
        action="job.canceled",
        target_type="job",
        target_id=str(job.id),
        tenant_id=job.tenant_id,
    )
    return serialize_job(session, job)


def retry_job(session: Session, job: Job, actor_id: UUID) -> Job:
    if job.state not in {"FAILED", "CANCELED"}:
        raise HTTPException(status_code=409, detail="Only failed or canceled jobs can be retried")
    job.state = "QUEUED"
    job.not_before = None
    job.cancel_requested_at = None
    job.error_category = None
    job.error_message = None
    job.progress = 0
    job.version += 1
    job.updated_at = _now()
    session.add(
        OutboxEvent(
            tenant_id=job.tenant_id,
            event_type="job.queued",
            payload_json={"job_id": str(job.id), "type": job.type},
        )
    )
    record_job_event(session, job, "job.retried")
    record_audit(
        session,
        action="job.retried",
        target_type="job",
        target_id=str(job.id),
        tenant_id=job.tenant_id,
        actor_id=actor_id,
    )
    return job


def reconcile_leases(
    session: Session,
    settings: Settings,
    expire_job_id: UUID | None = None,
) -> dict:
    set_rls_context(session, user_id=None, tenant_id=None, worker=True)
    now = _now()
    query = select(Job).where(Job.state.in_(tuple(ACTIVE_LEASE_STATES)))
    if expire_job_id is not None:
        query = select(Job).where(Job.id == expire_job_id)
    jobs = session.scalars(query.with_for_update()).all()
    recovered = 0
    for job in jobs:
        set_rls_context(session, user_id=None, tenant_id=job.tenant_id, worker=True)
        attempt = _active_attempt(session, job)
        if expire_job_id is None and (attempt is None or attempt.lease_until > now):
            continue
        if attempt is not None:
            attempt.state = "EXPIRED"
            attempt.finished_at = now
            attempt.error_code = "lease_expired"
            attempt.lease_until = now - timedelta(seconds=1)
        if job.attempt_count >= settings.job_max_attempts:
            job.state = "FAILED"
            job.error_category = "lease_expired"
            job.error_message = "Worker lease expired after the maximum attempts"
            record_job_event(session, job, "job.failed", payload={"reason": "lease_expired"})
        else:
            job.state = "QUEUED"
            job.not_before = None
            record_job_event(session, job, "job.requeued", payload={"reason": "lease_expired"})
        job.version += 1
        job.updated_at = now
        recovered += 1
    return {"recovered": recovered}


def publish_outbox(session: Session, redis_client) -> int:
    set_rls_context(session, user_id=None, tenant_id=None, worker=True)
    events = session.scalars(
        select(OutboxEvent)
        .where(OutboxEvent.processed_at.is_(None))
        .order_by(OutboxEvent.created_at.asc())
        .limit(50)
        .with_for_update(skip_locked=True)
    ).all()
    published = 0
    for event in events:
        redis_client.lpush("amap:cpu:jobs", event.payload_json.get("job_id", ""))
        event.processed_at = _now()
        event.attempt_count += 1
        published += 1
    return published


def list_workflows(session: Session) -> list[dict]:
    workflows = session.scalars(select(Workflow).where(Workflow.tenant_id.is_(None))).all()
    items = []
    for workflow in workflows:
        version = session.get(WorkflowVersion, workflow.active_version_id) if workflow.active_version_id else None
        items.append(
            {
                "id": str(workflow.id),
                "name": workflow.name,
                "module": workflow.module,
                "version": version.version if version else None,
                "schema": version.schema_json if version else {},
            }
        )
    return items
