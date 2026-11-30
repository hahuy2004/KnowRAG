from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DA_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    # Local development only; production still requires a separate security/deployment review.
    environment: Literal["development", "test"] = "development"
    host: str = "127.0.0.1"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    database_url: SecretStr = SecretStr(
        "postgresql+asyncpg://assistant:CHANGE_ME@127.0.0.1:5432/assistant"
    )
    redis_url: SecretStr = SecretStr("redis://127.0.0.1:6379/0")
    search_url: str = "http://127.0.0.1:9200"
    search_username: str = "elastic"
    search_password: SecretStr = SecretStr("CHANGE_ME")
    storage_url: str = "http://127.0.0.1:9000"
    rag_url: str = "http://127.0.0.1:8001"
    dependency_timeout_seconds: float = Field(default=2, ge=0.1, le=10)
    database_enabled: bool = False
    redis_enabled: bool = False
    search_enabled: bool = False
    storage_enabled: bool = False
    rag_enabled: bool = False
    access_ttl_seconds: int = Field(default=900, ge=60, le=3600)
    session_ttl_seconds: int = Field(default=604800, ge=3600, le=604800)
    cookie_secure: bool = False  # Only for loopback HTTP; enable when testing local HTTPS.

    @field_validator("search_url", "storage_url", "rag_url")
    @classmethod
    def validate_service_url(cls, value: str) -> str:
        parts = urlsplit(value)
        if (
            parts.scheme not in {"http", "https"}
            or not parts.hostname
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
            or parts.path not in {"", "/"}
        ):
            raise ValueError("Expected a service origin without credentials, path or query")
        return value.rstrip("/")

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, values: list[str]) -> list[str]:
        for value in values:
            parts = urlsplit(value)
            if value == "*" or parts.scheme not in {"http", "https"} or not parts.hostname:
                raise ValueError("Use explicit HTTP(S) origins; wildcard is not allowed")
            if parts.path not in {"", "/"} or parts.query or parts.fragment or parts.username:
                raise ValueError("CORS entries must be origins")
        return [value.rstrip("/") for value in values]


@lru_cache
def get_settings() -> Settings:
    return Settings()
