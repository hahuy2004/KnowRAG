from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from doc_assistant.contracts import (
    AuthorizedDocument,
    AuthorizedScope,
    Citation,
    EvidenceLocator,
    JobRead,
    SourceRead,
    StreamEvent,
    permits_evidence,
    select_sources,
)


def scope_with(*documents):
    return AuthorizedScope(
        actor_id=uuid4(),
        storage_scope_id=uuid4(),
        notebook_id=uuid4(),
        acl_revision="acl-1",
        corpus_revision="corpus-1",
        documents=documents,
    )


def test_empty_scope_denies_everything():
    assert not permits_evidence(scope_with(), uuid4(), uuid4())


def test_source_and_version_must_match_as_a_pair():
    first = AuthorizedDocument(source_id=uuid4(), document_version_id=uuid4())
    second = AuthorizedDocument(source_id=uuid4(), document_version_id=uuid4())
    scope = scope_with(first, second)
    assert permits_evidence(scope, first.source_id, first.document_version_id)
    assert not permits_evidence(scope, first.source_id, second.document_version_id)
    assert not permits_evidence(scope, uuid4(), first.document_version_id)


def test_selection_none_is_unchanged_but_empty_denies():
    document = AuthorizedDocument(source_id=uuid4(), document_version_id=uuid4())
    scope = scope_with(document)
    assert select_sources(scope, None) == scope
    assert select_sources(scope, set()).documents == ()
    assert select_sources(scope, {document.source_id}).documents == (document,)
    with pytest.raises(ValueError, match="outside"):
        select_sources(scope, {uuid4()})


def test_duplicate_grants_are_rejected():
    document = AuthorizedDocument(source_id=uuid4(), document_version_id=uuid4())
    with pytest.raises(ValidationError, match="Duplicate"):
        scope_with(document, document)


@pytest.mark.parametrize("status", ["ready", "degraded_searchable"])
def test_ready_source_requires_an_active_version(status):
    with pytest.raises(ValidationError, match="active version"):
        SourceRead(source_id=uuid4(), notebook_id=uuid4(), display_name="Synthetic", status=status)


def test_contracts_reject_undeclared_fields():
    with pytest.raises(ValidationError):
        SourceRead(
            source_id=uuid4(),
            notebook_id=uuid4(),
            display_name="Synthetic",
            status="queued",
            invented_permission=True,
        )


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"page_index_1_based": 0},
        {"cell_range": "A1:B4"},
        {"page_index_1_based": 1, "normalized_bbox": [0.8, 0.1, 0.2, 0.9]},
        {"page_index_1_based": 1, "normalized_bbox": [0, 0, 2, 1]},
        {"normalized_bbox": [0, 0, 1, 1], "sheet": "Sheet1"},
    ],
)
def test_invalid_locator_is_rejected(data):
    with pytest.raises(ValidationError):
        EvidenceLocator(**data)


def test_valid_citation_has_stable_ids_and_locator():
    citation = Citation(
        citation_id=uuid4(),
        source_id=uuid4(),
        document_version_id=uuid4(),
        chunk_id=uuid4(),
        excerpt="Synthetic evidence, not a real uploaded document.",
        locator=EvidenceLocator(page_index_1_based=2, normalized_bbox=(0.1, 0.2, 0.8, 0.9)),
    )
    assert citation.locator.page_index_1_based == 2


def test_job_progress_must_be_in_range():
    with pytest.raises(ValidationError):
        JobRead(
            job_id=uuid4(),
            source_id=uuid4(),
            document_version_id=uuid4(),
            status="queued",
            stage="accepted",
            progress=101,
            attempt=1,
            updated_at="2026-11-29T00:00:00Z",
        )


def test_stream_contract_discriminates_event_payload():
    adapter = TypeAdapter(StreamEvent)
    base = {"request_id": uuid4(), "message_id": uuid4(), "sequence": 0}
    delta = adapter.validate_python({**base, "event": "answer_delta", "text": "synthetic"})
    assert delta.event == "answer_delta"
    with pytest.raises(ValidationError):
        adapter.validate_python({**base, "event": "answer_delta"})
    with pytest.raises(ValidationError):
        adapter.validate_python({**base, "event": "complete", "status": "imaginary"})
