from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.core.schemas import Input
from shared.documents import Element


class SourceRename(Input):
    title: str = Field(min_length=1, max_length=255)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A title is required")
        return value.strip()


class SourceRead(BaseModel):
    id: str
    notebook_id: str
    title: str
    filename: str
    kind: str
    version_id: str
    version_number: int
    sha256: str
    size_bytes: int
    created_at: int
    job_id: str
    status: Literal["queued", "processing", "ready", "failed", "cancelled"]
    stage: str
    progress: int
    attempts: int
    error_code: str | None
    updated_at: int


class SourcePage(BaseModel):
    items: list[SourceRead]
    total: int
    page: int
    page_size: int


class UploadRead(BaseModel):
    items: list[SourceRead]
    replayed: bool


class ChunkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    version_id: str
    ordinal: int
    element_id: str
    section: str | None
    page: int | None
    bbox: list[float] | None
    text: str
    lexical_tokens: int


class ChunkPage(BaseModel):
    source_id: str
    version_id: str
    items: list[ChunkRead]
    total: int
    page: int
    page_size: int


class DocumentPage(BaseModel):
    source_id: str
    version_id: str
    parser_version: str
    tokenizer: str
    items: list[Element]
    total: int
    page: int
    page_size: int
