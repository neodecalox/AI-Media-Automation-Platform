from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from amap_api.config import get_settings
from amap_api.db import get_session
from amap_api.deps import AgentContext, get_agent_context
from amap_api.gateways import (
    claim_gateway_job,
    complete_gateway_job,
    enroll_gateway,
    fail_gateway_job,
    gateway_for_principal,
    heartbeat_gateway,
    progress_gateway_job,
    reconcile_gateway,
    report_inventory,
    rotate_credential,
    start_gateway_job,
)

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])


class EnrollRequest(BaseModel):
    enrollment_token: str
    label: str | None = None
    os: str = "unknown"
    agent_version: str = "0.1.0"
    capabilities: list[str] = Field(default_factory=lambda: ["device.get_health"])


class HeartbeatRequest(BaseModel):
    os: str | None = None
    agent_version: str | None = None


class InventoryRequest(BaseModel):
    devices: list[dict] = Field(default_factory=list)


class FencingRequest(BaseModel):
    fencing_token: int


class ProgressRequest(FencingRequest):
    progress: int | None = Field(default=None, ge=0, le=100)


class CompleteRequest(FencingRequest):
    result: dict


class FailRequest(FencingRequest):
    error_code: str = "agent_error"
    retryable: bool = True


def _gateway(db: Session, agent: AgentContext):
    return gateway_for_principal(db, agent.principal.id)


@router.get("/identity")
def agent_identity(agent: AgentContext = Depends(get_agent_context)) -> dict:
    return {
        "id": str(agent.principal.id),
        "tenant_id": str(agent.tenant_id),
        "kind": agent.principal.kind,
        "scopes": agent.principal.scopes,
    }


@router.post("/enroll")
def agent_enroll(payload: EnrollRequest, db: Session = Depends(get_session)) -> dict:
    body = enroll_gateway(
        db,
        enrollment_token=payload.enrollment_token,
        label=payload.label,
        os_name=payload.os,
        agent_version=payload.agent_version,
        capabilities=payload.capabilities,
        settings=get_settings(),
    )
    db.commit()
    return body


@router.post("/heartbeat")
def agent_heartbeat(
    payload: HeartbeatRequest | None = None,
    agent: AgentContext = Depends(get_agent_context),
    db: Session = Depends(get_session),
) -> dict:
    gateway = _gateway(db, agent)
    body = heartbeat_gateway(
        db,
        gateway,
        os_name=payload.os if payload else None,
        agent_version=payload.agent_version if payload else None,
    )
    db.commit()
    return body


@router.post("/inventory")
def agent_inventory(
    payload: InventoryRequest,
    agent: AgentContext = Depends(get_agent_context),
    db: Session = Depends(get_session),
) -> dict:
    gateway = _gateway(db, agent)
    body = report_inventory(db, gateway, payload.devices)
    db.commit()
    return body


@router.post("/jobs/claim")
def agent_claim(
    agent: AgentContext = Depends(get_agent_context),
    db: Session = Depends(get_session),
) -> dict:
    gateway = _gateway(db, agent)
    body = claim_gateway_job(db, get_settings(), gateway)
    db.commit()
    return body


@router.post("/jobs/{job_id}/lease")
def agent_lease(
    job_id: UUID,
    payload: FencingRequest,
    agent: AgentContext = Depends(get_agent_context),
    db: Session = Depends(get_session),
) -> dict:
    gateway = _gateway(db, agent)
    body = start_gateway_job(db, get_settings(), gateway, job_id, payload.fencing_token)
    db.commit()
    return body


@router.post("/jobs/{job_id}/progress")
def agent_progress(
    job_id: UUID,
    payload: ProgressRequest,
    agent: AgentContext = Depends(get_agent_context),
    db: Session = Depends(get_session),
) -> dict:
    gateway = _gateway(db, agent)
    body = progress_gateway_job(db, get_settings(), gateway, job_id, payload.fencing_token, payload.progress)
    db.commit()
    return body


@router.post("/jobs/{job_id}/complete")
def agent_complete(
    job_id: UUID,
    payload: CompleteRequest,
    agent: AgentContext = Depends(get_agent_context),
    db: Session = Depends(get_session),
) -> dict:
    gateway = _gateway(db, agent)
    body = complete_gateway_job(db, gateway, job_id, payload.fencing_token, payload.result)
    db.commit()
    return body


@router.post("/jobs/{job_id}/fail")
def agent_fail(
    job_id: UUID,
    payload: FailRequest,
    agent: AgentContext = Depends(get_agent_context),
    db: Session = Depends(get_session),
) -> dict:
    gateway = _gateway(db, agent)
    body = fail_gateway_job(
        db,
        get_settings(),
        gateway,
        job_id,
        payload.fencing_token,
        payload.error_code,
        payload.retryable,
    )
    db.commit()
    return body


@router.post("/reconcile")
def agent_reconcile(
    agent: AgentContext = Depends(get_agent_context),
    db: Session = Depends(get_session),
) -> dict:
    gateway = _gateway(db, agent)
    return reconcile_gateway(db, gateway)


@router.post("/credential/rotate")
def agent_rotate(
    agent: AgentContext = Depends(get_agent_context),
    db: Session = Depends(get_session),
) -> dict:
    gateway = _gateway(db, agent)
    body = rotate_credential(db, gateway, agent.principal, get_settings())
    db.commit()
    return body
