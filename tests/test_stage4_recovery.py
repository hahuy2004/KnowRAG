import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import select, update
from test_stage2 import account_app, headers, login  # noqa: F401
from test_stage3 import db_call, path, run, upload
from test_stage4 import document_fixture, get_job, prepare, search  # noqa: F401
from test_stage4 import retrieval as retrieval_fixture  # noqa: F401

from backend.core.security import now
from backend.db.models import User
from backend.retrieval.config import RetrievalError
from backend.retrieval.dispatcher import tick
from backend.retrieval.jobs import claim, discover, fail, index_version, progress
from backend.retrieval.models import RetrievalJob, SearchCleanup


@pytest.fixture
def retrieval(request):
    return request.getfixturevalue("retrieval_fixture")


def test_revision_mismatch_is_not_bm25_fallback(retrieval):
    retrieval[1].error = "embedding_revision_mismatch"
    item = prepare(retrieval)
    assert get_job(retrieval, item).status == "failed"
    assert not retrieval[2].docs
    retrieval[1].error = None
    another = prepare(retrieval, content=b"Another source about electricity.")
    assert get_job(retrieval, another).status == "ready"
    retrieval[1].error = "embedding_revision_mismatch"
    assert search(retrieval).status_code == 503


def test_missing_model_produces_explicit_lexical_only_job(retrieval):
    retrieval[1].error = "embedding_model_missing"
    item = prepare(retrieval)
    assert get_job(retrieval, item).status == "degraded"
    assert all("vector" not in doc for doc in retrieval[2].docs.values())


def test_transient_index_error_backoff_and_retry_cap(retrieval):
    documents, model, index, _ = retrieval
    item = upload(documents).json()["items"][0]
    run(documents, item)
    asyncio.run(db_call(documents[1], lambda db: discover(db, documents[1])))
    job = get_job(retrieval, item)
    def fail_check():
        raise RetrievalError("search_unavailable")
    index.check = fail_check
    asyncio.run(index_version(job.id, documents[1], embedding=model, index=index))
    assert get_job(retrieval, item).attempts == 1
    asyncio.run(index_version(job.id, documents[1], embedding=model, index=index))
    assert get_job(retrieval, item).attempts == 1  # Duplicate delivery cannot skip retry delay.
    async def due(db):
        await db.execute(update(RetrievalJob).where(RetrievalJob.id == job.id).values(updated_at=now() - 20))
        await db.commit()
    for expected in (2, 3):
        asyncio.run(db_call(documents[1], due))
        asyncio.run(index_version(job.id, documents[1], embedding=model, index=index))
        assert get_job(retrieval, item).attempts == expected
    assert get_job(retrieval, item).status == "failed"


def test_delete_after_external_bulk_blocks_publication(retrieval):
    documents, model, index, _ = retrieval
    item = upload(documents).json()["items"][0]
    run(documents, item)
    asyncio.run(db_call(documents[1], lambda db: discover(db, documents[1])))
    original = index.bulk
    def bulk_then_delete(docs):
        original(docs)
        response = documents[0].delete(path(documents, item), headers=headers(documents[0]))
        assert response.status_code == 204
    index.bulk = bulk_then_delete
    asyncio.run(index_version(get_job(retrieval, item).id, documents[1], embedding=model, index=index))
    assert get_job(retrieval, item).status == "deleted"
    assert search(retrieval).json()["results"] == []


def test_owner_disabled_after_bulk_cannot_publish_ready(retrieval):
    documents, model, index, _ = retrieval
    item = upload(documents).json()["items"][0]
    run(documents, item)
    asyncio.run(db_call(documents[1], lambda db: discover(db, documents[1])))
    original = index.bulk
    async def disable(db):
        await db.execute(update(User).where(User.username == "alice").values(is_active=False))
        await db.commit()
    def bulk_then_disable(docs):
        original(docs)
        asyncio.run(db_call(documents[1], disable))
    index.bulk = bulk_then_disable
    asyncio.run(index_version(get_job(retrieval, item).id, documents[1], embedding=model, index=index))
    assert get_job(retrieval, item).status == "failed"
    assert get_job(retrieval, item).error_code == "owner_inactive"


def test_resume_when_all_units_written_publishes_without_reembedding(retrieval):
    item = prepare(retrieval)
    documents, model, index, _ = retrieval
    job = get_job(retrieval, item)
    async def unpublish(db):
        await db.execute(update(RetrievalJob).where(RetrievalJob.id == job.id).values(status="queued"))
        await db.commit()
    asyncio.run(db_call(documents[1], unpublish))
    calls = model.calls
    asyncio.run(index_version(job.id, documents[1], embedding=model, index=index))
    assert get_job(retrieval, item).status == "ready"
    assert model.calls == calls


def test_cleanup_old_build_preserves_new_build_and_revisits_marker(retrieval):
    item = prepare(retrieval)
    documents, model, index, base = retrieval
    old = get_job(retrieval, item)
    assert documents[0].post(base + f"/sources/{item['id']}/reindex", headers=headers(documents[0])).status_code == 202
    newer = get_job(retrieval, item)
    asyncio.run(index_version(newer.id, documents[1], embedding=model, index=index))
    async def due(db):
        await db.execute(update(SearchCleanup).values(available_at=now() - 1))
        await db.commit()
    asyncio.run(db_call(documents[1], due))
    result = asyncio.run(tick(documents[1], sender=lambda _: None, index=index))
    assert result["cleaned"] == 1
    assert all(data["build_id"] == newer.build_id for data in index.docs.values())
    assert search(retrieval).json()["results"]
    # Simulate a very late stale write and collect it again using the retained marker.
    index.docs["late"] = {"build_id": old.build_id}
    asyncio.run(db_call(documents[1], due))
    asyncio.run(tick(documents[1], sender=lambda _: None, index=index))
    assert "late" not in index.docs
    assert asyncio.run(db_call(documents[1], lambda db: db.scalar(select(SearchCleanup.id))))


@pytest.mark.skipif(not os.environ.get("DA_STAGE2_TEST_DATABASE_URL"), reason="Publication races require owned PostgreSQL")
@pytest.mark.parametrize("operation", ["disable", "delete_source", "delete_notebook"])
def test_index_publication_concurrent_mutations(retrieval, operation):
    documents, _, _, _ = retrieval
    client, settings, _, notebook = documents
    owner_id = client.get("/api/v1/auth/me").json()["user"]["id"]
    item = upload(documents).json()["items"][0]
    run(documents, item)
    asyncio.run(db_call(settings, lambda db: discover(db, settings)))
    job = get_job(retrieval, item)
    claimed = asyncio.run(db_call(settings, lambda db: claim(db, job.id, settings)))
    active = claimed[0]
    if operation == "disable":
        login(client, "admin")
    barrier = Barrier(2)

    async def publish(db):
        result = await progress(db, active, 1, 1, False, final=True)
        if not result:
            await fail(db, active, "owner_inactive")
        return result

    def do_publish():
        barrier.wait(timeout=10)
        return asyncio.run(db_call(settings, publish))

    def do_mutate():
        barrier.wait(timeout=10)
        if operation == "disable":
            return client.patch(f"/api/v1/admin/users/{owner_id}", json={"is_active": False},
                                headers=headers(client)).status_code
        if operation == "delete_source":
            return client.delete(path(documents, item), headers=headers(client)).status_code
        return client.delete(f"/api/v1/notebooks/{notebook}", headers=headers(client)).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        publication, mutation = pool.submit(do_publish), pool.submit(do_mutate)
        published, status = publication.result(timeout=15), mutation.result(timeout=15)
    final = get_job(retrieval, item)
    if operation == "disable":
        assert status == 200
        assert (published, final.status) in {(True, "ready"), (False, "failed")}
    else:
        assert status == 204 and final.status == "deleted"
        assert search(retrieval).status_code == (404 if operation == "delete_notebook" else 200)
