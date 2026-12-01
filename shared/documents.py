"""Canonical ingestion artifact v1, shared by the API preview and isolated parser."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Element(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    type: Literal["text", "heading", "code"]
    text: str
    page: int | None = None
    bbox: list[float] | None = None
    line_start: int | None = None
    section: str | None = None


class Chunk(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    ordinal: int
    element_id: str
    section: str | None
    page: int | None
    bbox: list[float] | None
    text: str
    lexical_tokens: int = Field(ge=1)


class Document(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format_version: str = "1"
    source_id: str
    version_id: str
    parser_version: str = "stage3-text-v1"
    tokenizer: str = "unicode-lexical-48-v1"  # NOT an embedding/LLM tokenizer.
    elements: list[Element]
    chunks: list[Chunk]
