from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Pharma Intelligence API"
    app_env: str = "development"
    app_version: str = "0.1.0"
    database_url: str | None = None
    redis_url: str | None = None
    ai_provider: str | None = None
    cors_allowed_origins: str = "http://localhost:5174"
    cors_allow_credentials: bool = False
    log_level: str = "INFO"
    log_format: str = "text"
    api_docs_enabled: bool = True
    security_headers_enabled: bool = True
    hsts_enabled: bool = False
    hsts_max_age: int = 31536000
    content_security_policy: str | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    def cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_allowed_origins.split(",")
            if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
