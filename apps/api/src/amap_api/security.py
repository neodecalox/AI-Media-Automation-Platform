from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from amap_api.config import Settings

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def encode_access_token(
    settings: Settings,
    *,
    user_id: UUID,
    session_id: UUID,
    token_type: str = "human",
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "typ": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=settings.access_token_ttl_seconds)).timestamp()),
    }
    return jwt.encode(payload, settings.require_auth_secret(), algorithm="HS256")


def decode_access_token(settings: Settings, token: str) -> dict:
    return jwt.decode(token, settings.require_auth_secret(), algorithms=["HS256"])


def sign_object_token(
    settings: Settings,
    *,
    tenant_id: UUID,
    asset_id: UUID,
    action: str,
    expires_at: int,
) -> str:
    message = f"{tenant_id}:{asset_id}:{action}:{expires_at}".encode()
    return hmac.new(settings.require_auth_secret().encode(), message, hashlib.sha256).hexdigest()


def verify_object_token(
    settings: Settings,
    *,
    tenant_id: UUID,
    asset_id: UUID,
    action: str,
    expires_at: int,
    signature: str,
) -> bool:
    if expires_at < int(datetime.now(UTC).timestamp()):
        return False
    expected = sign_object_token(
        settings,
        tenant_id=tenant_id,
        asset_id=asset_id,
        action=action,
        expires_at=expires_at,
    )
    return hmac.compare_digest(expected, signature)
