from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from amap_api.config import get_settings
from amap_api.db import get_session, set_rls_context
from amap_api.models import Membership, ServicePrincipal, SessionToken, User
from amap_api.rbac import require_permission
from amap_api.security import decode_access_token, hash_token


@dataclass
class AuthContext:
    user: User
    session: SessionToken
    membership: Membership | None = None
    tenant_id: UUID | None = None
    role: str | None = None


@dataclass
class AgentContext:
    principal: ServicePrincipal
    tenant_id: UUID


def _bearer_token(request: Request) -> str | None:
    header = request.headers.get("Authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    cookie = request.cookies.get("amap_session")
    return cookie


def get_current_user(
    request: Request,
    db: Session = Depends(get_session),
) -> AuthContext:
    token = _bearer_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")
    settings = get_settings()
    try:
        payload = decode_access_token(settings, token)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired session") from exc
    if payload.get("typ") != "human":
        raise HTTPException(status_code=401, detail="Human session required")
    session_id = UUID(payload["sid"])
    user_id = UUID(payload["sub"])
    session_row = db.get(SessionToken, session_id)
    user = db.get(User, user_id)
    now = datetime.now(UTC)
    if (
        session_row is None
        or user is None
        or session_row.user_id != user.id
        or session_row.revoked_at is not None
        or session_row.expires_at <= now
        or session_row.token_hash != hash_token(token)
    ):
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    if user.status != "active":
        raise HTTPException(status_code=403, detail="Account is not active")
    set_rls_context(db, user_id=user.id, tenant_id=None)
    return AuthContext(user=user, session=session_row)


def get_tenant_context(
    auth: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_session),
    x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
) -> AuthContext:
    if not x_organization_id:
        raise HTTPException(status_code=422, detail="X-Organization-Id header is required")
    try:
        tenant_id = UUID(x_organization_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="X-Organization-Id must be a UUID") from exc
    set_rls_context(db, user_id=auth.user.id, tenant_id=tenant_id)
    membership = db.scalar(
        select(Membership).where(
            Membership.tenant_id == tenant_id,
            Membership.user_id == auth.user.id,
        )
    )
    if membership is None or membership.status != "active":
        raise HTTPException(status_code=404, detail="Organization not found")
    auth.membership = membership
    auth.tenant_id = tenant_id
    auth.role = membership.role
    return auth


def require_tenant_permission(permission: str):
    def dependency(auth: AuthContext = Depends(get_tenant_context)) -> AuthContext:
        require_permission(auth.role or "", permission)
        return auth

    return dependency


def get_agent_context(
    request: Request,
    db: Session = Depends(get_session),
) -> AgentContext:
    token = _bearer_token(request)
    if not token or not token.startswith("amap_agent_"):
        raise HTTPException(status_code=401, detail="Agent credential required")
    set_rls_context(db, user_id=None, tenant_id=None, worker=True)
    principal = db.scalar(
        select(ServicePrincipal).where(ServicePrincipal.token_hash == hash_token(token))
    )
    if principal is None or principal.status != "active" or principal.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Invalid agent credential")
    set_rls_context(db, user_id=None, tenant_id=principal.tenant_id)
    return AgentContext(principal=principal, tenant_id=principal.tenant_id)
