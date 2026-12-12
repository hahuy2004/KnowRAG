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
    ingestion_enabled: bool = False
    storage_access_key: SecretStr = SecretStr("")
    storage_secret_key: SecretStr = SecretStr("")
    storage_bucket: str = Field(default="knowrag-documents", pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    upload_file_bytes: int = Field(default=30 * 1024 * 1024, ge=1024, le=30 * 1024 * 1024)
    upload_request_bytes: int = Field(default=100 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)
    upload_max_files: int = Field(default=5, ge=1, le=5)
    notebook_storage_bytes: int = Field(default=200 * 1024 * 1024, ge=1024)
    notebook_max_sources: int = Field(default=200, ge=1, le=1000)
    notebook_pending_jobs: int = Field(default=50, ge=1, le=100)
    parser_timeout_seconds: int = Field(default=60, ge=5, le=90)
    parser_max_pages: int = Field(default=500, ge=1, le=1000)
    parser_max_text_chars: int = Field(default=2_000_000, ge=1000, le=5_000_000)
    artifact_max_bytes: int = Field(default=16 * 1024 * 1024, ge=1024, le=32 * 1024 * 1024)
    chunk_tokens: int = Field(default=400, ge=32, le=800)
    retrieval_enabled: bool = False
    embedding_url: str = "http://127.0.0.1:11434"
    embedding_model: str = "qwen3-embedding:0.6b"
    embedding_revision: str = ""  # Set explicitly from the local model probe; never auto-pull.
    embedding_dimensions: int = Field(default=1024, ge=32, le=4096)
    embedding_timeout_seconds: float = Field(default=45, ge=1, le=90)
    embedding_batch_size: int = Field(default=4, ge=1, le=16)
    embedding_input_bytes: int = Field(default=4096, ge=128, le=4096)
    retrieval_index_prefix: str = Field(default="knowrag-units", pattern=r"^[a-z][a-z0-9_-]{2,39}$")
    retrieval_search_seconds: float = Field(default=15, ge=1, le=20)
    retrieval_candidates: int = Field(default=60, ge=20, le=200)
    retrieval_text_budget: int = Field(default=16000, ge=2000, le=32000)
    retrieval_bm25_fallback: bool = True

    @field_validator("search_url", "storage_url", "rag_url", "embedding_url")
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
