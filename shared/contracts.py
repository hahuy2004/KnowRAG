"""Foundational inter-service contracts; implemented HTTP schemas live in backend feature modules."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

CONTRACT_VERSION = "0.1.0"


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceStatus(StrEnum):
    ACCEPTED = "accepted"
    QUEUED = "queued"
    PROCESSING = "processing"
    PUBLISHING = "publishing"
    READY = "ready"
    DEGRADED = "degraded_searchable"
    FAILED = "failed"
    CANCEL_REQUESTED = "cancel_requested"
    CANCELLED = "cancelled"
    DELETING = "deleting"
    DELETED = "deleted"


class SourceRead(Contract):
    source_id: UUID
    notebook_id: UUID
    display_name: str = Field(min_length=1, max_length=255)
    status: SourceStatus
    active_version_id: UUID | None = None

    @model_validator(mode="after")
    def searchable_requires_version(self) -> "SourceRead":
        if self.status in {SourceStatus.READY, SourceStatus.DEGRADED}:
            if self.active_version_id is None:
                raise ValueError("A searchable source must reference an active version")
        return self


class AuthorizedDocument(Contract):
    source_id: UUID
    document_version_id: UUID


class AuthorizedScope(Contract):
    """Trusted service contract; constructing this is NOT an authorization decision."""

    actor_id: UUID
    storage_scope_id: UUID
    notebook_id: UUID
    acl_revision: str = Field(min_length=1, max_length=100)
    corpus_revision: str = Field(min_length=1, max_length=100)
    documents: tuple[AuthorizedDocument, ...] = ()

    @model_validator(mode="after")
    def documents_are_unique(self) -> "AuthorizedScope":
        pairs = [(item.source_id, item.document_version_id) for item in self.documents]
        if len(pairs) != len(set(pairs)):
            raise ValueError("Duplicate source/version pair")
        return self


def permits_evidence(scope: AuthorizedScope, source_id: UUID, version_id: UUID) -> bool:
    return any(
        item.source_id == source_id and item.document_version_id == version_id
        for item in scope.documents
    )


def select_sources(scope: AuthorizedScope, selection: set[UUID] | None) -> AuthorizedScope:
    if selection is None:
        return scope
    permitted = {item.source_id for item in scope.documents}
    if not selection.issubset(permitted):
        raise ValueError("Selection is outside the authorized scope")
    return scope.model_copy(
        update={"documents": tuple(item for item in scope.documents if item.source_id in selection)}
    )


class EvidenceLocator(Contract):
    page_index_1_based: int | None = Field(default=None, ge=1)
    page_label: str | None = None
    paragraph_index_1_based: int | None = Field(default=None, ge=1)
    slide_index_1_based: int | None = Field(default=None, ge=1)
    sheet: str | None = Field(default=None, min_length=1)
    cell_range: str | None = Field(default=None, min_length=1)
    artifact_id: UUID | None = None
    normalized_bbox: tuple[float, float, float, float] | None = None

    @model_validator(mode="after")
    def validate_locator(self) -> "EvidenceLocator":
        if not any(
            value is not None
            for value in (
                self.page_index_1_based,
                self.paragraph_index_1_based,
                self.slide_index_1_based,
                self.sheet,
                self.artifact_id,
            )
        ):
            raise ValueError("At least one source locator is required")
        if self.cell_range and not self.sheet:
            raise ValueError("A cell range requires a sheet")
        if self.normalized_bbox is not None:
            x0, y0, x1, y1 = self.normalized_bbox
            if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
                raise ValueError("Bounding box must be ordered and normalized to 0..1")
            if self.page_index_1_based is None:
                raise ValueError("Bounding box requires a page")
        return self


class Citation(Contract):
    citation_id: UUID
    source_id: UUID
    document_version_id: UUID
    chunk_id: UUID
    excerpt: str = Field(min_length=1)
    locator: EvidenceLocator


class RetrievalResult(Contract):
    source_id: UUID
    document_version_id: UUID
    chunk_id: UUID
    text: str = Field(min_length=1)
    locator: EvidenceLocator
    score: float = Field(allow_inf_nan=False)
    retrieval_mode: Literal["bm25", "dense", "hybrid"]


class JobRead(Contract):
    job_id: UUID
    source_id: UUID
    document_version_id: UUID
    status: SourceStatus
    stage: str = Field(min_length=1)
    progress: int = Field(ge=0, le=100)
    attempt: int = Field(ge=1)
    updated_at: datetime
    error_code: str | None = None


class ErrorBody(Contract):
    code: str
    message: str
    retriable: bool = False
    request_id: str
    details: list[dict[str, str | list[str | int]]] = []


class ErrorEnvelope(Contract):
    error: ErrorBody


class EventBase(Contract):
    request_id: UUID
    message_id: UUID
    sequence: int = Field(ge=0)


class StatusEvent(EventBase):
    event: Literal["status"]
    status: Literal["retrieving", "generating"]


class AnswerDeltaEvent(EventBase):
    event: Literal["answer_delta"]
    text: str


class CitationUpdateEvent(EventBase):
    event: Literal["citation_update"]
    citations: list[Citation]


class ErrorEvent(EventBase):
    event: Literal["error"]
    error: ErrorBody


class CompleteEvent(EventBase):
    event: Literal["complete"]
    status: Literal["completed", "abstained", "busy", "failed", "interrupted"]


class HeartbeatEvent(EventBase):
    event: Literal["heartbeat"]


StreamEvent = Annotated[
    StatusEvent
    | AnswerDeltaEvent
    | CitationUpdateEvent
    | ErrorEvent
    | CompleteEvent
    | HeartbeatEvent,
    Field(discriminator="event"),
]


def contract_schemas() -> dict[str, object]:
    return {
        "contract_version": CONTRACT_VERSION,
        "implemented_business_endpoints": False,
        "schemas": {
            model.__name__: model.model_json_schema()
            for model in (
                SourceRead,
                JobRead,
                AuthorizedScope,
                EvidenceLocator,
                Citation,
                RetrievalResult,
                ErrorEnvelope,
            )
        },
        "stream_event": TypeAdapter(StreamEvent).json_schema(),
    }
