from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AMAP_", extra="ignore")

    env: str = "local"
    log_level: str = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    database_url: str = "postgresql+psycopg://amap:change-me-local-only@127.0.0.1:5432/amap"
    redis_url: str = "redis://127.0.0.1:6379/0"
    web_origin: str = "http://localhost:3000"
    public_api_base_url: str = "http://localhost:8000"
    s3_endpoint: str = "http://127.0.0.1:9000"
    s3_public_endpoint: str = "http://127.0.0.1:9000"
    s3_bucket: str = "amap-local"
    s3_region: str = "us-east-1"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    storage_backend: str = "local"
    storage_root: str = ".data/object-storage"
    readiness_timeout_seconds: float = 2.0
    auth_secret: str = ""
    access_token_ttl_seconds: int = 900
    signed_url_ttl_seconds: int = 300
    max_upload_bytes: int = 52_428_800
    default_media_quota_bytes: int = 104_857_600
    login_rate_limit: int = 10
    login_rate_window_seconds: int = 300
    worker_token: str = ""
    job_lease_seconds: int = 30
    job_max_attempts: int = 3
    enrollment_ttl_seconds: int = 600
    gateway_offline_seconds: int = 60
    gateway_credential_ttl_seconds: int = 86400

    @property
    def auto_verify_email(self) -> bool:
        return self.env in {"local", "test"}

    @property
    def expose_dev_tokens(self) -> bool:
        return self.env in {"local", "test"}

    def resolved_storage_root(self) -> Path:
        return Path(self.storage_root).resolve()

    def require_auth_secret(self) -> str:
        if len(self.auth_secret) < 32:
            raise RuntimeError("AMAP_AUTH_SECRET must be at least 32 characters")
        return self.auth_secret

    def require_worker_token(self) -> str:
        if len(self.worker_token) < 32:
            raise RuntimeError("AMAP_WORKER_TOKEN must be at least 32 characters")
        return self.worker_token


@lru_cache
def get_settings() -> Settings:
    return Settings()
