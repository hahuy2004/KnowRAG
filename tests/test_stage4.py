"""Synthetic unit/security tests. In-memory doubles never stand in for real model validation."""

import asyncio
import copy
import time
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select, update
from test_stage2 import account_app, headers, login  # noqa: F401
from test_stage3 import db_call, path, run, upload
from test_stage3 import documents as document_fixture  # noqa: F401

from backend.core.security import now
from backend.db.models import User
from backend.retrieval.config import RetrievalError, index_name, space_id
from backend.retrieval.dispatcher import tick
from backend.retrieval.elastic import ElasticIndex
from backend.retrieval.embedding import OllamaEmbedding
from backend.retrieval.jobs import claim, discover, index_version, progress
from backend.retrieval.models import RetrievalJob, SearchCleanup
from rag.retrieval.units import fuse, split_units
from shared.common.config import Settings


class SyntheticEmbedding:
    def __init__(self):
        self.error = None
        self.calls = 0

    def embed(self, texts, *, query=False):
        self.calls += 1
        if self.error:
            raise RetrievalError(self.error)
        return [[1.0] + [0.0] * 31 for _ in texts]


class MemoryIndex:
    def __init__(self):
        self.docs = {}
        self.calls = []
        self.poison = []
        self.hook = None

    def check(self):
        pass

    def bulk(self, docs):
        self.docs.update(copy.deepcopy(docs))

    def search(self, *, owner, notebook, builds, query, vector=None, limit=60):
        self.calls.append((owner, notebook, builds, vector is not None))
        result = [{"_id": key, "_source": copy.deepcopy(value)} for key, value in self.docs.items()
                  if value["owner_id"] == owner and value["notebook_id"] == notebook and value["build_id"] in builds]
        if self.hook:
            hook, self.hook = self.hook, None
            hook()
        return [*self.poison, *result][:limit]

    def delete_snapshot(self, name, space, build):
        self.docs = {key: value for key, value in self.docs.items() if value["build_id"] != build}


@pytest.fixture
def retrieval(request):
    documents = request.getfixturevalue("document_fixture")
    client, settings, _, notebook = documents
    settings.retrieval_enabled = True
    settings.embedding_revision = "a" * 64
    settings.embedding_dimensions = 32
    model, index = SyntheticEmbedding(), MemoryIndex()
    client.app.state.embedding, client.app.state.search_index = model, index
    return documents, model, index, f"/api/v1/notebooks/{notebook}/search"


def prepare(retrieval, content=b"Solar panels generate renewable electricity."):
    documents, model, index, _ = retrieval
    item = upload(documents, content=content).json()["items"][0]
    run(documents, item)
    asyncio.run(db_call(documents[1], lambda db: discover(db, documents[1])))
    job = get_job(retrieval, item)
    asyncio.run(index_version(job.id, documents[1], embedding=model, index=index))
    return item


def get_job(retrieval, item):
    async def read(db):
        return await db.scalar(select(RetrievalJob).where(RetrievalJob.version_id == item["version_id"]))
    return asyncio.run(db_call(retrieval[0][1], read))


def search(retrieval, **kwargs):
    documents, _, _, base = retrieval
    return documents[0].post(base, json={"query": "renewable electricity", **kwargs}, headers=headers(documents[0]))


@pytest.mark.parametrize("text", ["a" * 10000, "Tiếng Việt 日本語 😀" * 400, "  " * 4000, "x"])
def test_utf8_units_exact_bounded_and_stable(text):
    result = split_units("chunk", text, 128)
    assert result == split_units("chunk", text, 128)
    assert len({unit.id for unit in result}) == len(result)
    for unit in result:
        assert len(unit.text.encode()) <= 128
        assert text[unit.start:unit.end] == unit.text
    if text.strip():
        assert "".join(unit.text for unit in result) == text


def test_rrf_dedup_and_deterministic_ties():
    ranking = fuse(["a", "b", "a"], ["c", "b"], 3)
    assert ranking[0][0] == "b"
    assert len(ranking) == 3
    assert ranking == fuse(["a", "b"], ["c", "b"], 3)
    assert fuse([], [], 5) == []


@pytest.mark.parametrize("field,value", [
    ("embedding_revision", "b" * 64), ("embedding_dimensions", 64),
    ("embedding_model", "other:1"), ("embedding_input_bytes", 1024),
    ("retrieval_index_prefix", "other-index"),
])
def test_space_changes_for_incompatible_configuration(field, value):
    settings = Settings(_env_file=None, embedding_revision="a" * 64)
    assert space_id(settings) != space_id(settings.model_copy(update={field: value}))


@pytest.mark.parametrize("url", ["https://example.com", "http://host.docker.internal:11434", "http://127.0.0.2"])
def test_local_only_embedding_no_external_egress(url):
    with pytest.raises(RetrievalError, match="local_endpoints"):
        space_id(Settings(_env_file=None, embedding_revision="a" * 64, embedding_url=url))


def test_real_adapter_validates_vectors_instruction_and_digest(monkeypatch):
    settings = Settings(_env_file=None, embedding_revision="a" * 64, embedding_dimensions=32)
    calls = []

    def handle(request):
        import json
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": settings.embedding_model, "digest": "a" * 64}]})
        payload = json.loads(request.content)
        calls.append(payload)
        return httpx.Response(200, json={"embeddings": [[2] + [0] * 31]})
    original = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs))
    vector = OllamaEmbedding(settings).embed(["question"], query=True)[0]
    assert vector == [1] + [0] * 31
    assert calls[0]["truncate"] is False and calls[0]["input"][0].startswith("Instruct:")


@pytest.mark.parametrize("vector", [[], [0] * 32, [True] * 32, [float("inf")] * 32, ["text"] * 32])
def test_embedding_rejects_invalid_vectors(monkeypatch, vector):
    settings = Settings(_env_file=None, embedding_revision="a" * 64, embedding_dimensions=32)
    model = OllamaEmbedding(settings)
    monkeypatch.setattr(model, "model_digest", lambda: "a" * 64)
    # Use a minimal response double, because NaN/inf are deliberately not legal JSON.
    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def post(self, *args, **kwargs): return self
        def raise_for_status(self): pass
        def json(self): return {"embeddings": [vector]}
    monkeypatch.setattr(httpx, "Client", Client)
    with pytest.raises(RetrievalError, match="embedding_invalid"):
        model.embed(["text"])
    vector = [1e308] * 32
    with pytest.raises(RetrievalError, match="embedding_invalid"):
        model.embed(["text"])


def test_hybrid_authorized_evidence_and_empty_scope(retrieval):
    item = prepare(retrieval)
    documents, model, index, base = retrieval
    response = search(retrieval)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["used_mode"] == "hybrid" and not result["degraded"]
    assert result["results"][0]["source_id"] == item["id"]
    assert result["results"][0]["lexical_rank"] == 1 and result["results"][0]["dense_rank"] == 1
    assert all(call[0] and call[1] == documents[3] for call in index.calls)
    calls = model.calls, len(index.calls)
    assert search(retrieval, source_ids=[]).json()["results"] == []
    assert calls == (model.calls, len(index.calls))
    assert search(retrieval, source_ids=[str(uuid4())]).status_code == 404
    assert documents[0].post(base, json={"query": "x"}).status_code == 403
    login(documents[0], "bob")
    assert documents[0].get(base + "/sources").status_code == 404
    assert search(retrieval).status_code == 404
    login(documents[0], "admin")
    assert search(retrieval).status_code == 404


@pytest.mark.parametrize("mode", ["bm25", "dense", "hybrid"])
def test_modes_and_explicit_fallback(retrieval, mode):
    prepare(retrieval)
    documents, model, _, _ = retrieval
    model.error = "embedding_unavailable"
    result = search(retrieval, mode=mode).json()
    assert result["used_mode"] == "bm25"
    assert result["degraded"] is (mode != "bm25")
    if mode != "bm25":
        assert "query_embedding_unavailable" in result["warnings"]
        documents[1].retrieval_bm25_fallback = False
        assert search(retrieval, mode=mode).status_code == 503


def test_degraded_index_no_fake_vectors_and_reindex(retrieval):
    documents, model, index, base = retrieval
    model.error = "embedding_unavailable"
    item = prepare(retrieval)
    job = get_job(retrieval, item)
    assert job.status == "degraded" and all("vector" not in doc for doc in index.docs.values())
    result = search(retrieval).json()
    assert result["degraded"] and result["used_mode"] == "bm25"
    assert "some_sources_lexical_only" in result["warnings"]
    model.error = None
    response = documents[0].post(base + f"/sources/{item['id']}/reindex", headers=headers(documents[0]))
    assert response.status_code == 202
    newer = get_job(retrieval, item)
    assert newer.build_id != job.build_id
    assert search(retrieval).json()["results"] == []  # Old build is immediately unsearchable.
    asyncio.run(index_version(newer.id, documents[1], embedding=model, index=index))
    assert get_job(retrieval, item).status == "ready"
    assert search(retrieval).json()["results"]


@pytest.mark.parametrize("key,value", [
    ("owner_id", "another-owner"), ("version_id", "old-version"), ("build_id", "stale-build"),
    ("text", "injected text"), ("char_start", -1), ("char_end", 99999), ("space_id", "another-space"),
])
def test_untrusted_index_payload_is_never_returned(retrieval, key, value):
    prepare(retrieval)
    index = retrieval[2]
    for data in index.docs.values():
        data[key] = value
    assert search(retrieval).json()["results"] == []


def test_delete_during_search_and_index_fences(retrieval):
    item = prepare(retrieval)
    documents, _, index, _ = retrieval
    index.hook = lambda: documents[0].delete(path(documents, item), headers=headers(documents[0]))
    assert search(retrieval, mode="bm25").json()["results"] == []
    job = get_job(retrieval, item)
    assert job.status == "deleted"
    assert asyncio.run(db_call(documents[1], lambda db: db.scalar(select(SearchCleanup.id))))


def test_disable_owner_during_search_rejects_response(retrieval):
    prepare(retrieval)
    settings = retrieval[0][1]
    async def disable(db):
        await db.execute(update(User).where(User.username == "alice").values(is_active=False))
        await db.commit()
    retrieval[2].hook = lambda: asyncio.run(db_call(settings, disable))
    assert search(retrieval, mode="bm25").status_code == 401


def test_expired_lease_rotates_build_and_rejects_stale_publication(retrieval):
    documents, model, index, _ = retrieval
    item = upload(documents).json()["items"][0]
    run(documents, item)
    asyncio.run(db_call(documents[1], lambda db: discover(db, documents[1])))
    job = get_job(retrieval, item)
    claimed = asyncio.run(db_call(documents[1], lambda db: claim(db, job.id, documents[1])))
    old_run = claimed[0]
    async def expire(db):
        await db.execute(update(RetrievalJob).where(RetrievalJob.id == job.id).values(lease_expires_at=now() - 1))
        await db.commit()
    asyncio.run(db_call(documents[1], expire))
    asyncio.run(tick(documents[1], sender=lambda _: None, index=index))
    recovered = get_job(retrieval, item)
    assert recovered.build_id != job.build_id and recovered.status == "queued"
    assert not asyncio.run(db_call(documents[1], lambda db: progress(db, old_run, 1, 1, False, final=True)))


def test_index_duplicate_delivery_no_second_inference(retrieval):
    item = prepare(retrieval)
    documents, model, index, _ = retrieval
    count = model.calls
    asyncio.run(index_version(get_job(retrieval, item).id, documents[1], embedding=model, index=index))
    assert model.calls == count


def test_context_bound_to_element_version_and_budget(retrieval):
    prepare(retrieval, content=("Solar energy. " * 1000).encode())
    result = search(retrieval, top_k=20).json()
    assert result["results"]
    texts = [hit["text"] for hit in result["results"]]
    texts += [ctx["text"] for hit in result["results"] for ctx in hit["context"]]
    assert sum(map(len, texts)) <= retrieval[0][1].retrieval_text_budget
    assert len({ctx["chunk_id"] for hit in result["results"] for ctx in hit["context"]}) == sum(len(hit["context"]) for hit in result["results"])


@pytest.mark.parametrize("payload", [
    {"query": " "}, {"query": "x", "top_k": 21}, {"query": "x", "mode": "sql"},
    {"query": "x", "source_ids": ["invalid"]}, {"query": "x", "owner_id": "injected"},
])
def test_search_validates_limits(retrieval, payload):
    documents, _, _, base = retrieval
    assert documents[0].post(base, json=payload, headers=headers(documents[0])).status_code == 422


def test_search_deadline_is_bounded(retrieval):
    prepare(retrieval)
    retrieval[0][1].retrieval_search_seconds = 0.02
    retrieval[2].hook = lambda: time.sleep(0.1)
    assert search(retrieval, mode="bm25").status_code == 504


def test_elastic_filters_both_modes_and_partial_failures(monkeypatch):
    index = ElasticIndex(Settings(_env_file=None, embedding_revision="a" * 64))
    calls = []
    def request(method, path, payload=None, **kwargs):
        calls.append(payload)
        return {"hits": {"hits": []}, "_shards": {"failed": 0}}
    monkeypatch.setattr(index, "request", request)
    for vector in (None, [1.0] * 1024):
        index.search(owner="owner", notebook="notebook", builds=["build"], query="x", vector=vector)
    assert calls[0]["query"]["bool"]["filter"] == calls[1]["knn"]["filter"]
    assert not index.search(owner="x", notebook="x", builds=[], query="x")
    monkeypatch.setattr(index, "request", lambda *a, **kw: {"timed_out": True})
    with pytest.raises(RetrievalError, match="partial_failure"):
        index.search(owner="owner", notebook="notebook", builds=["build"], query="x")


def test_missing_revision_never_auto_downloads(retrieval):
    retrieval[0][1].embedding_revision = ""
    response = search(retrieval)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "embedding_revision_required"
    assert not retrieval[2].calls
    assert index_name(Settings(_env_file=None, embedding_revision="a" * 64,
                               retrieval_index_prefix="knowrag-units")).startswith("knowrag-units-")
