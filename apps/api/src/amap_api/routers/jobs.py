from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from amap_api.config import get_settings
from amap_api.db import get_session
from amap_api.deps import AuthContext, require_tenant_permission
from amap_api.gateways import submit_health_job
from amap_api.jobs import cancel_job, retry_job, serialize_job, submit_trim_job
from amap_api.models import Job, JobEvent, WorkflowRun

router = APIRouter(prefix="/api/v1", tags=["jobs"])


class TrimJobRequest(BaseModel):
    type: str
    inputs: dict
    output_constraints: dict
    project_id: UUID | None = None
    priority: int = Field(default=100, ge=1, le=1000)


class WorkflowRunRequest(BaseModel):
    workflow_id: UUID
    inputs: dict
    output_constraints: dict
    project_id: UUID | None = None


def _get_job(db: Session, tenant_id: UUID, job_id: UUID) -> Job:
    job = db.scalar(select(Job).where(Job.id == job_id, Job.tenant_id == tenant_id))
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.post("/jobs")
def create_job(
    payload: TrimJobRequest,
    auth: AuthContext = Depends(require_tenant_permission("jobs.write")),
    db: Session = Depends(get_session),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    if not idempotency_key:
        raise HTTPException(status_code=422, detail="Idempotency-Key is required")
    if payload.type == "device.get_health":
        try:
            device_id = UUID(str(payload.inputs.get("device_id") or payload.inputs.get("target_id")))
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail="inputs.device_id must be a UUID") from exc
        job = submit_health_job(
            db,
            tenant_id=auth.tenant_id,
            user_id=auth.user.id,
            device_id=device_id,
            payload=payload.output_constraints or payload.inputs.get("payload") or {},
            idempotency_key=idempotency_key,
        )
        body = serialize_job(db, job)
        db.commit()
        return body
    if payload.type != "clip.trim_render":
        raise HTTPException(status_code=422, detail="Unsupported job type")
    try:
        asset_id = UUID(str(payload.inputs.get("asset_id")))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="inputs.asset_id must be a UUID") from exc
    constraints = payload.output_constraints
    job = submit_trim_job(
        db,
        tenant_id=auth.tenant_id,
        user_id=auth.user.id,
        asset_id=asset_id,
        start_seconds=float(constraints.get("start_seconds", 0)),
        end_seconds=float(constraints.get("end_seconds", 0)),
        aspect_ratio=str(constraints.get("aspect_ratio", "16:9")),
        idempotency_key=idempotency_key,
        project_id=payload.project_id,
        settings=get_settings(),
    )
    body = serialize_job(db, job)
    db.commit()
    return body


@router.get("/jobs")
def list_jobs(
    auth: AuthContext = Depends(require_tenant_permission("jobs.read")),
    db: Session = Depends(get_session),
) -> dict:
    jobs = db.scalars(
        select(Job).where(Job.tenant_id == auth.tenant_id).order_by(Job.created_at.desc())
    ).all()
    return {"items": [serialize_job(db, job) for job in jobs]}


@router.get("/jobs/{job_id}")
def get_job(
    job_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("jobs.read")),
    db: Session = Depends(get_session),
) -> dict:
    return serialize_job(db, _get_job(db, auth.tenant_id, job_id))


@router.get("/jobs/{job_id}/events")
def list_job_events(
    job_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("jobs.read")),
    db: Session = Depends(get_session),
) -> dict:
    job = _get_job(db, auth.tenant_id, job_id)
    events = db.scalars(
        select(JobEvent).where(JobEvent.job_id == job.id).order_by(JobEvent.created_at.asc())
    ).all()
    return {
        "items": [
            {
                "id": str(event.id),
                "event_type": event.event_type,
                "progress": event.progress,
                "payload": event.safe_payload_json,
                "created_at": event.created_at.isoformat() if event.created_at else None,
            }
            for event in events
        ]
    }


@router.post("/jobs/{job_id}/cancel")
def request_cancel(
    job_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("jobs.cancel")),
    db: Session = Depends(get_session),
) -> dict:
    job = cancel_job(db, _get_job(db, auth.tenant_id, job_id), auth.user.id)
    body = serialize_job(db, job)
    db.commit()
    return body


@router.post("/jobs/{job_id}/retry")
def request_retry(
    job_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("jobs.write")),
    db: Session = Depends(get_session),
) -> dict:
    job = retry_job(db, _get_job(db, auth.tenant_id, job_id), auth.user.id)
    body = serialize_job(db, job)
    db.commit()
    return body


@router.get("/workflows")
def list_workflow_templates(
    auth: AuthContext = Depends(require_tenant_permission("jobs.read")),
    db: Session = Depends(get_session),
) -> dict:
    from amap_api.jobs import list_workflows

    return {"items": list_workflows(db)}


@router.post("/workflow-runs")
def create_workflow_run(
    payload: WorkflowRunRequest,
    auth: AuthContext = Depends(require_tenant_permission("jobs.write")),
    db: Session = Depends(get_session),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    job_payload = TrimJobRequest(
        type="clip.trim_render",
        inputs=payload.inputs,
        output_constraints=payload.output_constraints,
        project_id=payload.project_id,
    )
    return create_job(job_payload, auth, db, idempotency_key)


@router.get("/workflow-runs/{run_id}")
def get_workflow_run(
    run_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("jobs.read")),
    db: Session = Depends(get_session),
) -> dict:
    run = db.scalar(
        select(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.tenant_id == auth.tenant_id)
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Workflow run not found")
    jobs = db.scalars(select(Job).where(Job.run_id == run.id, Job.tenant_id == auth.tenant_id)).all()
    return {
        "id": str(run.id),
        "state": run.state,
        "project_id": str(run.project_id) if run.project_id else None,
        "jobs": [serialize_job(db, job) for job in jobs],
    }
