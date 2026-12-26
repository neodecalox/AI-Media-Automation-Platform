from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pyotp
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from amap_api.audit import record_audit
from amap_api.config import get_settings
from amap_api.db import get_session
from amap_api.deps import AuthContext, get_current_user
from amap_api.models import EmailToken, LoginAttempt, Membership, SessionToken, Tenant, User
from amap_api.security import (
    encode_access_token,
    hash_password,
    hash_token,
    new_token,
    verify_password,
)

router = APIRouter(prefix="/api/v1", tags=["auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    totp_code: str | None = None


class TokenConfirmRequest(BaseModel):
    token: str


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirmRequest(BaseModel):
    token: str
    password: str = Field(min_length=12, max_length=128)


def _issue_session(db: Session, user: User, response: Response) -> dict:
    settings = get_settings()
    session_row = SessionToken(
        user_id=user.id,
        token_hash="pending",
        expires_at=datetime.now(UTC) + timedelta(seconds=settings.access_token_ttl_seconds),
    )
    db.add(session_row)
    db.flush()
    token = encode_access_token(settings, user_id=user.id, session_id=session_row.id)
    session_row.token_hash = hash_token(token)
    response.set_cookie(
        "amap_session",
        token,
        httponly=True,
        samesite="lax",
        secure=settings.env not in {"local", "test"},
        max_age=settings.access_token_ttl_seconds,
        path="/",
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": settings.access_token_ttl_seconds,
        "user": {"id": str(user.id), "email": user.email, "status": user.status},
    }


@router.post("/auth/register")
def register(payload: RegisterRequest, db: Session = Depends(get_session)) -> dict:
    settings = get_settings()
    email = payload.email.lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(
        identity_subject=f"local:{email}",
        email=email,
        password_hash=hash_password(payload.password),
        status="active" if settings.auto_verify_email else "pending_verification",
    )
    db.add(user)
    db.flush()
    verification_token = None
    if not settings.auto_verify_email:
        verification_token = new_token()
        db.add(
            EmailToken(
                user_id=user.id,
                purpose="verify_email",
                token_hash=hash_token(verification_token),
                expires_at=datetime.now(UTC) + timedelta(hours=24),
            )
        )
    record_audit(db, action="auth.register", target_type="user", target_id=str(user.id), actor_id=user.id)
    db.commit()
    body = {"id": str(user.id), "email": user.email, "status": user.status}
    if verification_token and settings.expose_dev_tokens:
        body["verification_token"] = verification_token
    return body


@router.post("/auth/verify-email")
def verify_email(payload: TokenConfirmRequest, db: Session = Depends(get_session)) -> dict:
    token_row = db.scalar(
        select(EmailToken).where(
            EmailToken.token_hash == hash_token(payload.token),
            EmailToken.purpose == "verify_email",
        )
    )
    now = datetime.now(UTC)
    if token_row is None or token_row.used_at is not None or token_row.expires_at <= now:
        raise HTTPException(status_code=400, detail="Verification token is invalid or expired")
    user = db.get(User, token_row.user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="Verification token is invalid or expired")
    user.status = "active"
    token_row.used_at = now
    db.commit()
    return {"status": "active"}


@router.post("/auth/login")
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_session)) -> dict:
    settings = get_settings()
    email = payload.email.lower()
    window_start = datetime.now(UTC) - timedelta(seconds=settings.login_rate_window_seconds)
    attempts = db.scalar(
        select(func.count()).select_from(LoginAttempt).where(
            LoginAttempt.email == email,
            LoginAttempt.created_at >= window_start,
        )
    )
    if int(attempts or 0) >= settings.login_rate_limit:
        raise HTTPException(status_code=429, detail="Too many login attempts")
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(payload.password, user.password_hash):
        db.add(LoginAttempt(email=email))
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if user.status != "active":
        raise HTTPException(status_code=403, detail="Account is not verified")
    if user.platform_role == "platform_admin" or user.mfa_enabled:
        if not user.mfa_secret or not payload.totp_code:
            raise HTTPException(status_code=401, detail="MFA code required")
        if not pyotp.TOTP(user.mfa_secret).verify(payload.totp_code, valid_window=1):
            raise HTTPException(status_code=401, detail="Invalid MFA code")
    body = _issue_session(db, user, response)
    record_audit(db, action="auth.login", target_type="user", target_id=str(user.id), actor_id=user.id)
    db.commit()
    return body


@router.post("/auth/logout")
def logout(
    response: Response,
    auth: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> dict:
    auth.session.revoked_at = datetime.now(UTC)
    record_audit(
        db,
        action="auth.logout",
        target_type="session",
        target_id=str(auth.session.id),
        actor_id=auth.user.id,
    )
    db.commit()
    response.delete_cookie("amap_session", path="/")
    return {"status": "logged_out"}


@router.post("/auth/password-reset")
def password_reset(payload: PasswordResetRequest, db: Session = Depends(get_session)) -> dict:
    settings = get_settings()
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    reset_token = None
    if user is not None:
        reset_token = new_token()
        db.add(
            EmailToken(
                user_id=user.id,
                purpose="password_reset",
                token_hash=hash_token(reset_token),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        db.commit()
    body = {"status": "accepted"}
    if reset_token and settings.expose_dev_tokens:
        body["reset_token"] = reset_token
    return body


@router.post("/auth/password-reset/confirm")
def password_reset_confirm(
    payload: PasswordResetConfirmRequest, db: Session = Depends(get_session)
) -> dict:
    token_row = db.scalar(
        select(EmailToken).where(
            EmailToken.token_hash == hash_token(payload.token),
            EmailToken.purpose == "password_reset",
        )
    )
    now = datetime.now(UTC)
    if token_row is None or token_row.used_at is not None or token_row.expires_at <= now:
        raise HTTPException(status_code=400, detail="Reset token is invalid or expired")
    user = db.get(User, token_row.user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="Reset token is invalid or expired")
    user.password_hash = hash_password(payload.password)
    token_row.used_at = now
    sessions = db.scalars(select(SessionToken).where(SessionToken.user_id == user.id)).all()
    for session_row in sessions:
        session_row.revoked_at = now
    db.commit()
    return {"status": "password_updated"}


@router.get("/me")
def me(auth: AuthContext = Depends(get_current_user), db: Session = Depends(get_session)) -> dict:
    memberships = db.scalars(select(Membership).where(Membership.user_id == auth.user.id)).all()
    organizations = []
    for membership in memberships:
        tenant = db.get(Tenant, membership.tenant_id)
        if tenant is None:
            continue
        organizations.append(
            {
                "id": str(tenant.id),
                "name": tenant.name,
                "slug": tenant.slug,
                "role": membership.role,
                "status": membership.status,
            }
        )
    return {
        "id": str(auth.user.id),
        "email": auth.user.email,
        "status": auth.user.status,
        "organizations": organizations,
    }


@router.post("/auth/mfa/setup")
def mfa_setup(auth: AuthContext = Depends(get_current_user), db: Session = Depends(get_session)) -> dict:
    secret = pyotp.random_base32()
    auth.user.mfa_secret = secret
    db.commit()
    return {
        "secret": secret,
        "otpauth_url": pyotp.TOTP(secret).provisioning_uri(
            name=auth.user.email, issuer_name="AI Media Automation Platform"
        ),
    }


@router.post("/auth/mfa/enable")
def mfa_enable(
    payload: TokenConfirmRequest,
    auth: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_session),
) -> dict:
    if not auth.user.mfa_secret or not pyotp.TOTP(auth.user.mfa_secret).verify(payload.token, valid_window=1):
        raise HTTPException(status_code=400, detail="Invalid MFA code")
    auth.user.mfa_enabled = True
    record_audit(
        db,
        action="auth.mfa_enabled",
        target_type="user",
        target_id=str(auth.user.id),
        actor_id=auth.user.id,
    )
    db.commit()
    return {"mfa_enabled": True}
