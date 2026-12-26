from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from amap_api.audit import record_audit
from amap_api.config import get_settings
from amap_api.db import get_session, set_rls_context
from amap_api.deps import AuthContext, get_current_user, require_tenant_permission
from amap_api.models import (
    Invitation,
    Membership,
    ServicePrincipal,
    Tenant,
    TenantEntitlement,
    User,
)
from amap_api.rbac import ROLES
from amap_api.security import hash_token, new_token

router = APIRouter(prefix="/api/v1", tags=["organizations"])


class OrganizationCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    timezone: str = "UTC"


class InvitationCreateRequest(BaseModel):
    email: EmailStr
    role: str


class InvitationAcceptRequest(BaseModel):
    token: str


class MembershipUpdateRequest(BaseModel):
    role: str | None = None
    status: str | None = None


class EntitlementUpdateRequest(BaseModel):
    media_bytes: int = Field(ge=1)


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "organization"


@router.get("/organizations")
def list_organizations(
    auth: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> dict:
    memberships = db.scalars(select(Membership).where(Membership.user_id == auth.user.id)).all()
    items = []
    for membership in memberships:
        tenant = db.get(Tenant, membership.tenant_id)
        if tenant is None:
            continue
        items.append(
            {
                "id": str(tenant.id),
                "name": tenant.name,
                "slug": tenant.slug,
                "role": membership.role,
                "status": membership.status,
                "timezone": tenant.timezone,
            }
        )
    return {"items": items}


@router.post("/organizations")
def create_organization(
    payload: OrganizationCreateRequest,
    auth: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> dict:
    settings = get_settings()
    base_slug = _slugify(payload.name)
    slug = base_slug
    suffix = 1
    while db.scalar(select(Tenant).where(Tenant.slug == slug)) is not None:
        suffix += 1
        slug = f"{base_slug}-{suffix}"
    tenant = Tenant(name=payload.name, slug=slug, timezone=payload.timezone)
    db.add(tenant)
    db.flush()
    set_rls_context(db, user_id=auth.user.id, tenant_id=tenant.id)
    db.add(Membership(tenant_id=tenant.id, user_id=auth.user.id, role="owner", status="active"))
    db.add(
        TenantEntitlement(
            tenant_id=tenant.id,
            module="core",
            enabled=True,
            quota_config={
                "media_bytes": settings.default_media_quota_bytes,
                "concurrent_jobs": 2,
                "gateway_count": 1,
                "device_count": 5,
            },
        )
    )
    db.add(
        TenantEntitlement(
            tenant_id=tenant.id,
            module="device",
            enabled=True,
            quota_config={"gateway_count": 1, "device_count": 5},
        )
    )
    for module in ("workflow", "clip"):
        db.add(
            TenantEntitlement(
                tenant_id=tenant.id,
                module=module,
                enabled=True,
                quota_config={},
            )
        )
    record_audit(
        db,
        action="organization.created",
        target_type="tenant",
        target_id=str(tenant.id),
        tenant_id=tenant.id,
        actor_id=auth.user.id,
    )
    db.commit()
    return {"id": str(tenant.id), "name": tenant.name, "slug": tenant.slug, "role": "owner"}


@router.get("/organizations/{org_id}/members")
def list_members(
    org_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("members.read")),
    db: Session = Depends(get_session),
) -> dict:
    if auth.tenant_id != org_id:
        raise HTTPException(status_code=404, detail="Organization not found")
    memberships = db.scalars(select(Membership).where(Membership.tenant_id == org_id)).all()
    items = []
    for membership in memberships:
        user = db.get(User, membership.user_id)
        items.append(
            {
                "user_id": str(membership.user_id),
                "email": user.email if user else None,
                "role": membership.role,
                "status": membership.status,
            }
        )
    return {"items": items}


@router.post("/organizations/{org_id}/invitations")
def create_invitation(
    org_id: UUID,
    payload: InvitationCreateRequest,
    auth: AuthContext = Depends(require_tenant_permission("members.manage")),
    db: Session = Depends(get_session),
) -> dict:
    settings = get_settings()
    if auth.tenant_id != org_id:
        raise HTTPException(status_code=404, detail="Organization not found")
    if payload.role not in ROLES or payload.role == "owner":
        raise HTTPException(status_code=422, detail="Invitation role is invalid")
    token = new_token()
    invitation = Invitation(
        tenant_id=org_id,
        role=payload.role,
        email=payload.email.lower(),
        token_hash=hash_token(token),
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )
    db.add(invitation)
    db.flush()
    record_audit(
        db,
        action="membership.invited",
        target_type="invitation",
        target_id=str(invitation.id),
        tenant_id=org_id,
        actor_id=auth.user.id,
        metadata={"role": payload.role},
    )
    db.commit()
    body = {"id": str(invitation.id), "email": invitation.email, "role": invitation.role}
    if settings.expose_dev_tokens:
        body["token"] = token
    return body


@router.post("/invitations/accept")
def accept_invitation(
    payload: InvitationAcceptRequest,
    auth: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> dict:
    invitation = db.scalar(select(Invitation).where(Invitation.token_hash == hash_token(payload.token)))
    now = datetime.now(UTC)
    if invitation is None or invitation.accepted_at is not None or invitation.expires_at <= now:
        raise HTTPException(status_code=400, detail="Invitation is invalid or expired")
    if invitation.email != auth.user.email:
        raise HTTPException(status_code=403, detail="Invitation email does not match the signed-in user")
    set_rls_context(db, user_id=auth.user.id, tenant_id=invitation.tenant_id)
    existing = db.scalar(
        select(Membership).where(
            Membership.tenant_id == invitation.tenant_id,
            Membership.user_id == auth.user.id,
        )
    )
    if existing is None:
        db.add(
            Membership(
                tenant_id=invitation.tenant_id,
                user_id=auth.user.id,
                role=invitation.role,
                status="active",
            )
        )
    invitation.accepted_at = now
    record_audit(
        db,
        action="membership.accepted",
        target_type="tenant",
        target_id=str(invitation.tenant_id),
        tenant_id=invitation.tenant_id,
        actor_id=auth.user.id,
        metadata={"role": invitation.role},
    )
    db.commit()
    return {"organization_id": str(invitation.tenant_id), "role": invitation.role}


@router.patch("/organizations/{org_id}/members/{user_id}")
def update_member(
    org_id: UUID,
    user_id: UUID,
    payload: MembershipUpdateRequest,
    auth: AuthContext = Depends(require_tenant_permission("members.manage")),
    db: Session = Depends(get_session),
) -> dict:
    if auth.tenant_id != org_id:
        raise HTTPException(status_code=404, detail="Organization not found")
    membership = db.scalar(
        select(Membership).where(Membership.tenant_id == org_id, Membership.user_id == user_id)
    )
    if membership is None:
        raise HTTPException(status_code=404, detail="Member not found")
    if membership.role == "owner" and auth.role != "owner":
        raise HTTPException(status_code=403, detail="Only an owner can change the owner membership")
    if payload.role is not None:
        if payload.role not in ROLES:
            raise HTTPException(status_code=422, detail="Role is invalid")
        membership.role = payload.role
    if payload.status is not None:
        if payload.status not in {"active", "suspended"}:
            raise HTTPException(status_code=422, detail="Membership status is invalid")
        membership.status = payload.status
    record_audit(
        db,
        action="membership.updated",
        target_type="membership",
        target_id=str(membership.id),
        tenant_id=org_id,
        actor_id=auth.user.id,
        metadata={"role": membership.role, "status": membership.status},
    )
    db.commit()
    return {"user_id": str(user_id), "role": membership.role, "status": membership.status}


@router.get("/modules")
def list_modules(
    auth: AuthContext = Depends(require_tenant_permission("org.read")),
    db: Session = Depends(get_session),
) -> dict:
    rows = db.scalars(
        select(TenantEntitlement).where(TenantEntitlement.tenant_id == auth.tenant_id)
    ).all()
    return {
        "items": [
            {
                "module": row.module,
                "enabled": row.enabled,
                "quota_config": row.quota_config,
            }
            for row in rows
        ]
    }


@router.patch("/entitlements/core")
def update_core_entitlement(
    payload: EntitlementUpdateRequest,
    auth: AuthContext = Depends(require_tenant_permission("entitlements.manage")),
    db: Session = Depends(get_session),
) -> dict:
    entitlement = db.scalar(
        select(TenantEntitlement).where(
            TenantEntitlement.tenant_id == auth.tenant_id,
            TenantEntitlement.module == "core",
        )
    )
    if entitlement is None:
        raise HTTPException(status_code=404, detail="Entitlement not found")
    quota = dict(entitlement.quota_config)
    quota["media_bytes"] = payload.media_bytes
    entitlement.quota_config = quota
    record_audit(
        db,
        action="entitlement.updated",
        target_type="tenant_entitlement",
        target_id=str(entitlement.id),
        tenant_id=auth.tenant_id,
        actor_id=auth.user.id,
        metadata={"media_bytes": payload.media_bytes},
    )
    db.commit()
    return {"module": "core", "quota_config": entitlement.quota_config}


@router.post("/organizations/{org_id}/agent-principals")
def create_agent_principal(
    org_id: UUID,
    auth: AuthContext = Depends(require_tenant_permission("agents.manage")),
    db: Session = Depends(get_session),
) -> dict:
    if auth.tenant_id != org_id:
        raise HTTPException(status_code=404, detail="Organization not found")
    raw = f"amap_agent_{new_token()}"
    principal = ServicePrincipal(
        tenant_id=org_id,
        kind="agent",
        label="m1-test-agent",
        token_hash=hash_token(raw),
        scopes=["agent.identity"],
    )
    db.add(principal)
    db.flush()
    record_audit(
        db,
        action="agent.principal_created",
        target_type="service_principal",
        target_id=str(principal.id),
        tenant_id=org_id,
        actor_id=auth.user.id,
    )
    db.commit()
    return {"id": str(principal.id), "token": raw, "kind": "agent"}
