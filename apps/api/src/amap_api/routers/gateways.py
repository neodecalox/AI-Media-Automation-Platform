from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from amap_api.config import get_settings
from amap_api.db import get_session
from amap_api.deps import AuthContext, require_tenant_permission
from amap_api.gateways import (
    create_enrollment,
    revoke_device,
    revoke_gateway,
    serialize_device,
    serialize_gateway,
)
from amap_api.models import Device, Gateway

router = APIRouter(prefix="/api/v1", tags=["gateways"])


class EnrollmentRequest(BaseModel):
    label: str = Field(default="gateway", min_length=1, max_length=80)


class RenameRequest(BaseModel):
    label: str = Field(min_length=1, max_length=80)


def _gateway(db: Session, tenant_id: UUID, gateway_id: UUID) -> Gateway:
    gateway = db.scalar(select(Gateway).where(Gateway.id == gateway_id, Gateway.tenant_id == tenant_id))
    if gateway is None:
        raise HTTPException(status_code=404, detail="Gateway not found")
    return gateway


def _device(db: Session, tenant_id: UUID, device_id: UUID) -> Device:
    device = db.scalar(select(Device).where(Device.id == device_id, Device.tenant_id == tenant_id))
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@router.post("/gateway-enrollments")
def create_gateway_enrollment(
    payload: EnrollmentRequest,
    auth: AuthContext = Depends(require_tenant_permission("gateways.manage")),
    db: Session = Depends(get_session),
) -> dict:
    body = create_enrollment(
        db,
        tenant_id=auth.tenant_id,
        user_id=auth.user.id,
        label=payload.label,
        settings=get_settings(),
    )
    db.commit()
    return body


@router.get("/gateways")
def list_gateways(
    auth: AuthContext = Depends(require_tenant_permission("gateways.read")),
    db: Session = Depends(get_session),
) -> dict:
    settings = get_settings()
    gateways = db.scalars(
        select(Gateway).where(Gateway.tenant_id == auth.tenant_id).order_by(Gateway.created_at.desc())
    ).all()
    items = []
    for gateway in gateways:
        count = db.scalar(
            select(func.count()).select_from(Device).where(
                Device.gateway_id == gateway.id,
                Device.revoked_at.is_(None),
            )
        )
        items.append(serialize_gateway(gateway, settings, int(count or 0)))
    return {"items": items}


@router.post("/gateways/{gateway_id}/revoke")
def revoke_gateway_route(
    gateway_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("gateways.manage")),
    db: Session = Depends(get_session),
) -> dict:
    gateway = revoke_gateway(db, _gateway(db, auth.tenant_id, gateway_id), auth.user.id)
    body = serialize_gateway(gateway, get_settings())
    db.commit()
    return body


@router.get("/gateways/{gateway_id}/devices")
def list_gateway_devices(
    gateway_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("devices.read")),
    db: Session = Depends(get_session),
) -> dict:
    gateway = _gateway(db, auth.tenant_id, gateway_id)
    devices = db.scalars(
        select(Device).where(Device.gateway_id == gateway.id, Device.tenant_id == auth.tenant_id)
    ).all()
    return {"items": [serialize_device(device) for device in devices]}


@router.get("/devices")
def list_devices(
    auth: AuthContext = Depends(require_tenant_permission("devices.read")),
    db: Session = Depends(get_session),
) -> dict:
    devices = db.scalars(
        select(Device).where(Device.tenant_id == auth.tenant_id).order_by(Device.created_at.desc())
    ).all()
    return {"items": [serialize_device(device) for device in devices]}


@router.post("/devices/{device_id}/revoke")
def revoke_device_route(
    device_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("devices.manage")),
    db: Session = Depends(get_session),
) -> dict:
    device = revoke_device(db, _device(db, auth.tenant_id, device_id), auth.user.id)
    body = serialize_device(device)
    db.commit()
    return body


@router.post("/devices/{device_id}/rename")
def rename_device(
    device_id: UUID,
    payload: RenameRequest,
    auth: AuthContext = Depends(require_tenant_permission("devices.manage")),
    db: Session = Depends(get_session),
) -> dict:
    device = _device(db, auth.tenant_id, device_id)
    device.label = payload.label
    body = serialize_device(device)
    db.commit()
    return body
