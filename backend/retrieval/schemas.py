from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from backend.core.schemas import Input

Mode = Literal["bm25", "dense", "hybrid"]


class SearchInput(Input):
    query: str = Field(min_length=1, max_length=1000)
    source_ids: list[UUID] | None = Field(default=None, max_length=200)
    mode: Mode = "hybrid"
    top_k: int = Field(default=5, ge=1, le=20)
    expand: bool = True

    @field_validator("query")
    @classmethod
    def clean_query(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A query is required")
        try:
            value.encode("utf-8")
        except UnicodeError:
            raise ValueError("Invalid Unicode query") from None
        return value.strip()


class IndexRead(BaseModel):
    source_id: str
    version_id: str
    title: str
    ingestion_status: str
    status: str
    cursor: int
    total_units: int
    error_code: str | None
    build_id: str | None


class IndexPage(BaseModel):
    space_id: str
    model: str
    items: list[IndexRead]


class ContextRead(BaseModel):
    chunk_id: str
    text: str
    page: int | None
    bbox: list[float] | None


class EvidenceRead(BaseModel):
    unit_id: str
    source_id: str
    version_id: str
    chunk_id: str
    title: str
    filename: str
    text: str
    char_start: int
    char_end: int
    page: int | None
    bbox: list[float] | None
    section: str | None
    score: float = Field(allow_inf_nan=False)
    lexical_rank: int | None
    dense_rank: int | None
    context: list[ContextRead] = []


class SearchRead(BaseModel):
    requested_mode: Mode
    used_mode: Mode
    space_id: str
    selected_sources: int
    indexed_sources: int
    degraded: bool
    warnings: list[str]
    results: list[EvidenceRead]
    elapsed_ms: float
