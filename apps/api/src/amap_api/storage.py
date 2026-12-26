from __future__ import annotations

from pathlib import Path
from uuid import UUID

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from amap_api.config import Settings
from amap_api.security import sign_object_token


class StorageError(RuntimeError):
    pass


def object_key(tenant_id: UUID, asset_id: UUID) -> str:
    return f"tenants/{tenant_id}/assets/{asset_id}"


class LocalStorage:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.root = settings.resolved_storage_root()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not str(path).startswith(str(self.root)):
            raise StorageError("Invalid object key")
        return path

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get_bytes(self, key: str) -> bytes:
        path = self._path(key)
        if not path.exists():
            raise StorageError("Object not found")
        return path.read_bytes()

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.exists():
            path.unlink()

    def signed_upload_url(self, tenant_id: UUID, asset_id: UUID, expires_at: int) -> str:
        signature = sign_object_token(
            self.settings,
            tenant_id=tenant_id,
            asset_id=asset_id,
            action="upload",
            expires_at=expires_at,
        )
        return (
            f"{self.settings.public_api_base_url}/api/v1/assets/{asset_id}/content"
            f"?tenant_id={tenant_id}&action=upload&expires={expires_at}&signature={signature}"
        )

    def signed_download_url(self, tenant_id: UUID, asset_id: UUID, expires_at: int) -> str:
        signature = sign_object_token(
            self.settings,
            tenant_id=tenant_id,
            asset_id=asset_id,
            action="download",
            expires_at=expires_at,
        )
        return (
            f"{self.settings.public_api_base_url}/api/v1/assets/{asset_id}/content"
            f"?tenant_id={tenant_id}&action=download&expires={expires_at}&signature={signature}"
        )


class S3Storage:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=Config(signature_version="s3v4"),
        )
        self.public_client = boto3.client(
            "s3",
            endpoint_url=settings.s3_public_endpoint or settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=Config(signature_version="s3v4"),
        )
        self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.settings.s3_bucket)
        except ClientError:
            self.client.create_bucket(Bucket=self.settings.s3_bucket)

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(
            Bucket=self.settings.s3_bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    def get_bytes(self, key: str) -> bytes:
        try:
            response = self.client.get_object(Bucket=self.settings.s3_bucket, Key=key)
        except ClientError as exc:
            raise StorageError("Object not found") from exc
        return response["Body"].read()

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.settings.s3_bucket, Key=key)

    def signed_upload_url(self, tenant_id: UUID, asset_id: UUID, expires_at: int) -> str:
        ttl = max(1, expires_at - _now())
        return self.public_client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.settings.s3_bucket,
                "Key": object_key(tenant_id, asset_id),
            },
            ExpiresIn=ttl,
        )

    def signed_download_url(self, tenant_id: UUID, asset_id: UUID, expires_at: int) -> str:
        ttl = max(1, expires_at - _now())
        return self.public_client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.settings.s3_bucket,
                "Key": object_key(tenant_id, asset_id),
            },
            ExpiresIn=ttl,
        )


def _now() -> int:
    from datetime import UTC, datetime

    return int(datetime.now(UTC).timestamp())


def get_storage(settings: Settings) -> LocalStorage | S3Storage:
    if settings.storage_backend == "s3":
        return S3Storage(settings)
    return LocalStorage(settings)
