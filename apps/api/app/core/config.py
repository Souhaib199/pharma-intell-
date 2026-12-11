import os
from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Pharma Intelligence API"
    app_env: str = "development"
    app_version: str = "0.1.0"
    database_url: str | None = None
    redis_url: str | None = None
    redis_socket_connect_timeout_seconds: float = 1.0
    redis_socket_timeout_seconds: float = 1.0
    redis_health_check_interval_seconds: int = 30
    ai_provider: str | None = None
    cors_allowed_origins: str = "http://localhost:5174"
    cors_allow_credentials: bool = True
    log_level: str = "INFO"
    log_format: str = "text"
    api_docs_enabled: bool = True
    security_headers_enabled: bool = True
    hsts_enabled: bool = False
    hsts_max_age: int = 31536000
    content_security_policy: str | None = None
    session_ttl_seconds: int = 28800
    session_cookie_name: str = "pharma_session"
    session_cookie_secure: bool = False
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    portal_session_ttl_seconds: int = 28800
    portal_session_cookie_name: str = "pharma_portal_session"
    portal_csrf_cookie_name: str = "pharma_portal_csrf"
    portal_invitation_ttl_seconds: int = 86400
    portal_password_reset_ttl_seconds: int = 1800
    portal_email_provider: str | None = None
    email_provider: Literal["disabled", "smtp", "test"] = "disabled"
    email_from_address: str | None = None
    email_from_name: str = "Pharma Intelligence"
    email_smtp_host: str | None = None
    email_smtp_port: int = 587
    email_smtp_username: str | None = None
    email_smtp_password: str | None = None
    email_smtp_starttls: bool = True
    email_smtp_timeout_seconds: float = 10.0
    communication_payload_encryption_key: str | None = None
    communication_max_attempts: int = 5
    communication_retry_base_seconds: int = 30
    communication_retry_max_seconds: int = 3600
    communication_processing_lease_seconds: int = 300
    communication_worker_interval_seconds: int = 5
    communication_worker_batch_size: int = 25
    communication_retention_days: int = 90
    communication_dead_letter_retention_days: int = 365
    consumer_email_verification_ttl_seconds: int = 86400
    market_session_ttl_seconds: int = 28800
    market_session_cookie_name: str = "pharma_market_session"
    market_csrf_cookie_name: str = "pharma_market_csrf"
    market_request_cooldown_seconds: int = 60
    market_max_active_requests: int = 10
    market_max_active_reservations: int = 10
    market_offer_ttl_hours: int = 48
    market_reservation_ttl_hours: int = 24
    market_action_limit: int = 30
    market_action_window_seconds: int = 60
    frontend_public_base_url: str = "http://localhost:5174"
    csrf_cookie_name: str = "pharma_csrf"
    csrf_header_name: str = "X-CSRF-Token"
    password_hash_time_cost: int = 3
    password_hash_memory_cost: int = 65536
    password_hash_parallelism: int = 4
    password_hash_hash_len: int = 32
    password_hash_salt_len: int = 16
    password_min_length: int = 12
    password_max_length: int = 1024
    #: Encrypts each person's two-step sign-in secret at rest. Without it the
    #: app still runs, but nobody can turn two-step sign-in on.
    mfa_encryption_key: str | None = None
    auth_throttle_enabled: bool = True
    auth_throttle_fail_closed: bool = True
    auth_throttle_key_secret: str | None = None
    auth_throttle_account_limit: int = 20
    auth_throttle_account_window_seconds: int = 900
    auth_throttle_source_limit: int = 30
    auth_throttle_source_window_seconds: int = 60
    auth_throttle_combined_limit: int = 5
    auth_throttle_combined_window_seconds: int = 300
    document_storage_backend: Literal["local", "s3"] = "local"
    document_storage_path: str = "/tmp/pharma-intelligence-documents"
    document_storage_max_bytes: int = 10_000_000
    document_storage_s3_bucket: str | None = None
    document_storage_s3_endpoint: str | None = None
    document_storage_s3_access_key: str | None = None
    document_storage_s3_secret_key: str | None = None
    document_storage_s3_region: str | None = None
    document_storage_s3_access_key_env: str = "DOCUMENT_STORAGE_S3_ACCESS_KEY"
    document_storage_s3_secret_key_env: str = "DOCUMENT_STORAGE_S3_SECRET_KEY"
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout_seconds: float = 30.0
    db_pool_recycle_seconds: int = 1800
    readiness_redis_required: bool = True
    build_version: str = os.getenv("RENDER_GIT_COMMIT", "development")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_production_throttling(self) -> "Settings":
        if self.app_env.lower() in {"production", "prod"} and self.auth_throttle_enabled:
            if not self.redis_url:
                raise ValueError("REDIS_URL is required when production throttling is enabled.")
            if not self.auth_throttle_key_secret:
                raise ValueError(
                    "AUTH_THROTTLE_KEY_SECRET is required when production throttling is enabled."
                )
        if self.email_provider == "smtp" and not self.communication_payload_encryption_key:
            raise ValueError(
                "COMMUNICATION_PAYLOAD_ENCRYPTION_KEY is required when SMTP email is enabled."
            )
        if self.email_provider == "smtp" and (
            not self.email_smtp_host or not self.email_from_address
        ):
            raise ValueError("SMTP email requires EMAIL_SMTP_HOST and EMAIL_FROM_ADDRESS.")
        return self

    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
