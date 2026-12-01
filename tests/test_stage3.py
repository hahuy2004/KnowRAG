import asyncio
import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pymupdf
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_stage2 import account_app, headers, login  # noqa: F401 -- shared isolated DB fixture

from backend.core.security import now
from backend.jobs.dispatcher import tick
from backend.jobs.models import IngestionJob, JobOutbox
from backend.jobs.worker import claim, ingest, publish
from backend.sources.models import Source, SourceChunk, StoredObject
from backend.sources.storage import ObjectStorage, StorageUnavailable
from rag.ingestion.errors import ParseFailure
from rag.ingestion.parser import parse_document
from shared.common.db import make_engine


class MemoryStorage(ObjectStorage):
    """Only a unit-test fake. Real S3/Celery coverage is a separate smoke harness."""

    def __init__(self):
        self.objects = {}
        self.fail_put = False
        self.fail_delete = False

    def put(self, key, path):
        if self.fail_put:
            raise StorageUnavailable
        self.objects[key] = path.read_bytes()

    def read(self, key, limit):
        if key not in self.objects or len(self.objects[key]) > limit:
            raise StorageUnavailable
        return self.objects[key]

    def download(self, key, path, limit):
        path.write_bytes(self.read(key, limit))

    def delete(self, key):
        if self.fail_delete:
            raise StorageUnavailable
        self.objects.pop(key, None)


@pytest.fixture
def documents(request):
    client, _url = request.getfixturevalue("account_app")
    settings = client.app.state.settings
    settings.ingestion_enabled = True
    storage = MemoryStorage()
    client.app.state.object_storage = storage
    login(client)
    response = client.post("/api/v1/notebooks", json={"title": "Documents"}, headers=headers(client))
    assert response.status_code == 201
    notebook = response.json()["id"]
    return client, settings, storage, notebook


def upload(documents, filename="sample.txt", content=b"Synthetic document content.", key=None, batch=None):
    client, _, _, notebook = documents
    return client.post(
        f"/api/v1/notebooks/{notebook}/sources",
        files=batch or [("files", (filename, content, "application/octet-stream"))],
        headers={**headers(client), "Idempotency-Key": key or str(uuid4())},
    )


def path(documents, source, suffix=""):
    return f"/api/v1/notebooks/{documents[3]}/sources/{source['id']}{suffix}"


async def db_call(settings, action):
    engine = make_engine(settings.database_url.get_secret_value())
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            return await action(db)
    finally:
        await engine.dispose()


def run(documents, item):
    asyncio.run(ingest(item["job_id"], documents[1], documents[2]))


def make_pdf(*, scan=False, encrypted=False):
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        if scan:
            pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20))
            pixmap.clear_with(255)
            page.insert_image(page.rect, stream=pixmap.tobytes("png"))
        else:
            page.insert_text((72, 72), "Synthetic PDF evidence on page one.")
        if encrypted:
            return pdf.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="SyntheticOwner", user_pw="SyntheticUser")
        return pdf.tobytes()


def test_upload_is_durable_private_and_idempotent(documents):
    client, _, storage, _ = documents
    key = str(uuid4())
    response = upload(documents, key=key)
    assert response.status_code == 202, response.text
    item = response.json()["items"][0]
    assert item["status"] == "queued"
    assert item["sha256"] == hashlib.sha256(b"Synthetic document content.").hexdigest()
    assert item["version_number"] == 1
    UUID(item["id"])
    UUID(item["version_id"])
    assert "object_key" not in response.text and "originals/" not in response.text
    assert len(storage.objects) == 1
    replay = upload(documents, key=key)
    assert replay.status_code == 202
    assert replay.json()["replayed"] is True
    assert replay.json()["items"][0]["id"] == item["id"]
    assert len(storage.objects) == 1
    assert upload(documents, key=key, content=b"Changed payload").status_code == 409
    listing = client.get(f"/api/v1/notebooks/{documents[3]}/sources").json()
    assert listing["total"] == 1
    assert client.get(path(documents, item, "/chunks")).status_code == 409


@pytest.mark.parametrize("filename,content,status,code", [
    ("bad.exe", b"MZbinary", 415, "unsupported_file_type"),
    ("fake.pdf", b"not a PDF", 422, "invalid_pdf_signature"),
    ("binary.txt", b"\x00data", 422, "invalid_text_file"),
    ("encoding.md", b"\xff\xfehello", 422, "invalid_text_encoding"),
    ("empty.txt", b"", 422, "empty_file"),
    ("archive.txt", b"PK\x03\x04archive", 422, "invalid_text_file"),
])
def test_upload_validation_never_accepts_bad_files(documents, filename, content, status, code):
    response = upload(documents, filename, content)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert documents[2].objects == {}


def test_batch_validation_is_atomic_and_count_limited(documents):
    valid = ("files", ("ok.txt", b"valid content", "text/plain"))
    invalid = ("files", ("bad.pdf", b"bad header", "application/pdf"))
    assert upload(documents, batch=[valid, invalid]).status_code == 422
    assert not documents[2].objects
    assert upload(documents, batch=[valid] * 6).status_code == 400
    assert not documents[2].objects


def test_size_pending_and_storage_quotas(documents):
    client, settings, _, notebook = documents
    settings.upload_file_bytes = 1024
    assert upload(documents, content=b"x" * 1025).status_code == 413
    settings.notebook_pending_jobs = 1
    item = upload(documents).json()["items"][0]
    assert upload(documents).status_code == 429
    assert client.post(path(documents, item, "/cancel"), headers=headers(client)).status_code == 200
    settings.notebook_storage_bytes = 1024
    assert upload(documents, content=b"large " * 170).status_code == 409
    settings.notebook_max_sources = 1
    assert upload(documents).status_code == 409
    assert client.get(f"/api/v1/notebooks/{notebook}/sources").json()["total"] == 1


def test_storage_outage_does_not_acknowledge_an_upload(documents):
    documents[2].fail_put = True
    response = upload(documents)
    assert response.status_code == 503
    assert "storage_unavailable" == response.json()["error"]["code"]
    client, _, _, notebook = documents
    assert client.get(f"/api/v1/notebooks/{notebook}/sources").json()["total"] == 0


@pytest.mark.parametrize("kind", ["txt", "md", "pdf"])
def test_real_parser_worker_publishes_artifact_chunks_and_download(documents, kind):
    client, _, storage, _ = documents
    content = make_pdf() if kind == "pdf" else ("# Kiến thức 日本語\n\nNội dung tài liệu riêng. " * 600).encode()
    response = upload(documents, f"document.{kind}", content)
    assert response.status_code == 202, response.text
    item = response.json()["items"][0]
    run(documents, item)
    read = client.get(path(documents, item))
    assert read.json()["status"] == "ready", read.text
    chunks = client.get(path(documents, item, "/chunks")).json()
    assert chunks["total"] > 0
    assert chunks["version_id"] == item["version_id"]
    assert all(c["lexical_tokens"] <= 400 and c["element_id"] for c in chunks["items"])
    if kind == "pdf":
        assert chunks["items"][0]["page"] == 1
        assert len(chunks["items"][0]["bbox"]) == 4
    else:
        assert "日本語" in "".join(c["text"] for c in chunks["items"])
    document = client.get(path(documents, item, "/document")).json()
    assert document["total"] > 0
    assert document["tokenizer"] == "unicode-lexical-48-v1"
    downloaded = client.get(path(documents, item, "/download"))
    assert downloaded.content == content
    assert downloaded.headers["content-type"] == "application/octet-stream"
    assert "attachment;" in downloaded.headers["content-disposition"]
    assert downloaded.headers["x-content-type-options"] == "nosniff"
    before = len(storage.objects)
    run(documents, item)  # Duplicate delivery must not republish or duplicate chunks.
    assert len(storage.objects) == before
    assert client.get(path(documents, item, "/chunks")).json()["total"] == chunks["total"]


@pytest.mark.parametrize("content,code", [
    (make_pdf(scan=True), "needs_ocr"),
    (make_pdf(encrypted=True), "encrypted_pdf"),
    (b"%PDF-1.7\nmalformed", "invalid_pdf"),
    (b"  \n\n ", "empty_content"),
])
def test_unreadable_documents_are_failed_not_ready(documents, content, code):
    client = documents[0]
    item = upload(documents, "bad.pdf" if content.startswith(b"%PDF") else "blank.txt", content).json()["items"][0]
    run(documents, item)
    response = client.get(path(documents, item))
    assert response.json()["status"] == "failed", response.text
    assert response.json()["error_code"] == code
    assert client.get(path(documents, item, "/chunks")).status_code == 409
    assert client.post(path(documents, item, "/retry"), headers=headers(client)).json()["status"] == "queued"


@pytest.mark.parametrize("other", ["bob", "admin"])
def test_all_source_endpoints_are_owner_only_even_for_admin(documents, other):
    client = documents[0]
    item = upload(documents).json()["items"][0]
    login(client, other)
    base = path(documents, item)
    assert client.get(f"/api/v1/notebooks/{documents[3]}/sources").status_code == 404
    for suffix in ("", "/chunks", "/document", "/download"):
        assert client.get(base + suffix).status_code == 404
    assert client.patch(base, json={"title": "stolen"}, headers=headers(client)).status_code == 404
    assert client.delete(base, headers=headers(client)).status_code == 404
    for action in ("cancel", "retry"):
        assert client.post(base + "/" + action, headers=headers(client)).status_code == 404
    assert upload(documents).status_code == 404


def test_source_mutations_require_csrf_and_strict_inputs(documents):
    client = documents[0]
    item = upload(documents, "../../safe.txt").json()["items"][0]
    assert item["filename"] == "safe.txt"
    assert client.post(f"/api/v1/notebooks/{documents[3]}/sources",
                       files={"files": ("bad.txt", b"x")}, headers={"Idempotency-Key": str(uuid4())}).status_code == 403
    assert client.delete(path(documents, item)).status_code == 403
    assert client.post(path(documents, item, "/cancel")).status_code == 403
    assert client.patch(path(documents, item), json={"title": " ", "owner_id": str(uuid4())},
                        headers=headers(client)).status_code == 422
    renamed = client.patch(path(documents, item), json={"title": "  Tài liệu mới  "}, headers=headers(client))
    assert renamed.json()["title"] == "Tài liệu mới"
    assert renamed.json()["filename"] == "safe.txt"


def test_cancel_delete_and_notebook_delete_fence_late_results(documents, tmp_path):
    client, settings, _, notebook = documents
    item = upload(documents).json()["items"][0]
    old = asyncio.run(db_call(settings, lambda db: claim(db, item["job_id"])))
    assert old is not None
    original = tmp_path / "late.txt"
    original.write_text("Late result must never become visible.", encoding="utf-8")
    document = parse_document(original, "txt", old.source_id, old.version_id)
    cancelled = client.post(path(documents, item, "/cancel"), headers=headers(client))
    assert cancelled.json()["status"] == "cancelled"
    assert asyncio.run(db_call(settings, lambda db: publish(db, old, document))) is False
    run(documents, item)
    assert client.get(path(documents, item)).json()["status"] == "cancelled"
    assert client.delete(f"/api/v1/notebooks/{notebook}", headers=headers(client)).status_code == 204
    assert asyncio.run(db_call(settings, lambda db: publish(db, old, document))) is False
    assert client.get(path(documents, item)).status_code == 404


def test_delete_hides_now_cleans_later_and_idempotency_never_resurrects(documents):
    client, settings, storage, _ = documents
    key = str(uuid4())
    item = upload(documents, key=key).json()["items"][0]
    run(documents, item)
    assert len(storage.objects) == 2
    assert client.delete(path(documents, item), headers=headers(client)).status_code == 204
    assert client.get(path(documents, item)).status_code == 404
    assert upload(documents, key=key).status_code == 410
    assert len(storage.objects) == 2  # Deliberate grace, not a false claim of immediate physical purge.

    async def expire_objects(db):
        await db.execute(update(StoredObject).where(StoredObject.state != "active").values(not_before=now() - 1))
        await db.commit()
    asyncio.run(db_call(settings, expire_objects))
    storage.fail_delete = True
    asyncio.run(tick(settings, sender=lambda _: None, storage=storage))
    assert len(storage.objects) == 2
    storage.fail_delete = False
    asyncio.run(db_call(settings, expire_objects))
    result = asyncio.run(tick(settings, sender=lambda _: None, storage=storage))
    assert result["deleted_objects"] >= 2
    assert storage.objects == {}

    async def count_chunks(db):
        return await db.scalar(select(func.count()).select_from(SourceChunk))
    assert asyncio.run(db_call(settings, count_chunks)) == 0


def test_lease_recovery_outbox_redelivery_and_stale_worker_fencing(documents, tmp_path):
    client, settings, storage, _ = documents
    item = upload(documents).json()["items"][0]
    old = asyncio.run(db_call(settings, lambda db: claim(db, item["job_id"])))
    assert old

    async def expire(db):
        await db.execute(update(IngestionJob).where(IngestionJob.id == old.job_id).values(lease_expires_at=now() - 1))
        await db.commit()
    asyncio.run(db_call(settings, expire))
    sent = []
    result = asyncio.run(tick(settings, sender=sent.append, storage=storage))
    assert result["recovered"] == 1 and old.job_id in sent
    original = tmp_path / "stale.txt"
    original.write_text("stale content", encoding="utf-8")
    document = parse_document(original, "txt", old.source_id, old.version_id)
    assert asyncio.run(db_call(settings, lambda db: publish(db, old, document))) is False
    run(documents, item)
    current = client.get(path(documents, item)).json()
    assert current["status"] == "ready" and current["attempts"] == 2


def test_broker_outage_keeps_queued_job_and_dispatches_again(documents):
    client, settings, storage, _ = documents
    item = upload(documents).json()["items"][0]

    def unavailable(_job):
        raise ConnectionError("PRIVATE_BROKER_SECRET")
    result = asyncio.run(tick(settings, sender=unavailable, storage=storage))
    assert result["dispatched"] == 0
    assert client.get(path(documents, item)).json()["status"] == "queued"

    async def expire(db):
        await db.execute(update(JobOutbox).values(available_at=now() - 1))
        await db.commit()
    asyncio.run(db_call(settings, expire))
    sent = []
    assert asyncio.run(tick(settings, sender=sent.append, storage=storage))["dispatched"] == 1
    assert sent == [item["job_id"]]


def test_staging_objects_from_interrupted_uploads_are_reclaimed(documents):
    _, settings, storage, _ = documents
    storage.fail_put = True
    assert upload(documents).status_code == 503

    async def expire(db):
        await db.execute(update(StoredObject).values(not_before=now() - 1))
        await db.commit()
    asyncio.run(db_call(settings, expire))
    result = asyncio.run(tick(settings, sender=lambda _: None, storage=storage))
    assert result["deleted_objects"] == 1


def test_parser_bounds_and_unicode_fallback(tmp_path):
    original = tmp_path / "bounded.txt"
    original.write_text("日本語" * 4000, encoding="utf-8")
    doc = parse_document(original, "txt", str(uuid4()), str(uuid4()), chunk_tokens=32)
    assert len(doc.chunks) > 1
    assert all(c.lexical_tokens <= 32 for c in doc.chunks)
    assert "".join(c.text for c in doc.chunks) == "日本語" * 4000
    with pytest.raises(ParseFailure, match="content_limit"):
        parse_document(original, "txt", str(uuid4()), str(uuid4()), max_chars=10)
    original.write_bytes(make_pdf())
    with pytest.raises(ParseFailure, match="page_limit"):
        parse_document(original, "pdf", str(uuid4()), str(uuid4()), max_pages=0)


def test_retry_cannot_bypass_pending_job_quota(documents):
    client, settings, _, _ = documents
    settings.notebook_pending_jobs = 1
    first = upload(documents).json()["items"][0]
    assert client.post(path(documents, first, "/cancel"), headers=headers(client)).status_code == 200
    assert upload(documents).status_code == 202
    response = client.post(path(documents, first, "/retry"), headers=headers(client))
    assert response.status_code == 429
    assert client.get(path(documents, first)).json()["status"] == "cancelled"


def test_original_checksum_is_verified_for_download_and_processing(documents):
    client, _, storage, _ = documents
    item = upload(documents).json()["items"][0]
    key = f"originals/{item['id']}/{item['version_id']}"
    storage.objects[key] = b"corrupted"
    assert client.get(path(documents, item, "/download")).status_code == 503
    run(documents, item)
    current = client.get(path(documents, item)).json()
    assert current["status"] == "failed" and current["error_code"] == "checksum_mismatch"


def test_empty_or_corrupt_artifact_never_leaks_internal_errors(documents):
    client, _, storage, _ = documents
    item = upload(documents).json()["items"][0]
    run(documents, item)
    artifact = next(key for key in storage.objects if key.startswith("artifacts/"))
    storage.objects[artifact] = b'{"internal_secret": "PRIVATE_TEST_ONLY"}'
    response = client.get(path(documents, item, "/document"))
    assert response.status_code == 503 and "PRIVATE_TEST_ONLY" not in response.text


def test_file_and_source_pagination_validation(documents):
    client = documents[0]
    for name in ("first.txt", "second.md"):
        assert upload(documents, name).status_code == 202
    base = f"/api/v1/notebooks/{documents[3]}/sources"
    assert len(client.get(base + "?page_size=1").json()["items"]) == 1
    assert client.get(base + "?page=3&page_size=1").json()["items"] == []
    assert client.get(base + "?page=" + "9" * 100).status_code == 422
    assert client.get(base + "?page_size=101").status_code == 422


def test_wire_limit_applies_without_content_length(settings_factory):
    from fastapi.testclient import TestClient
    from starlette.applications import Starlette
    from starlette.requests import Request
    from starlette.responses import Response
    from starlette.routing import Route

    from backend.sources.middleware import UploadBodyLimit

    async def consume(request: Request):
        await request.body()
        return Response("ok")
    app = Starlette(routes=[Route("/", consume, methods=["POST"])])
    app.add_middleware(UploadBodyLimit, max_bytes=1024)
    with TestClient(app) as client:
        assert client.post("/", content=iter([b"x" * 700, b"y" * 700])).status_code == 413


def test_parser_process_is_killed_on_timeout(documents, tmp_path, monkeypatch):
    from backend.jobs.worker import parse_child

    settings = documents[1]
    item = upload(documents).json()["items"][0]
    current = asyncio.run(db_call(settings, lambda db: claim(db, item["job_id"])))
    assert current
    settings.parser_timeout_seconds = 0  # Instrumentation only, not an accepted configuration.

    class StuckChild:
        def __init__(self):
            self.killed = False

        def poll(self):
            return None if not self.killed else -9

        def kill(self):
            self.killed = True

        def wait(self):
            return -9
    child = StuckChild()
    monkeypatch.setattr("backend.jobs.worker.subprocess.Popen", lambda *_args, **_kwargs: child)
    async def timed_out():
        engine = make_engine(settings.database_url.get_secret_value())
        try:
            with pytest.raises(ParseFailure, match="parser_timeout"):
                await parse_child(tmp_path / "input", tmp_path / "output", current, settings,
                                  async_sessionmaker(engine, expire_on_commit=False))
        finally:
            # PostgreSQL connections must be disposed on the same loop that used them.
            await engine.dispose()
    asyncio.run(timed_out())
    assert child.killed


def test_txt_line_provenance_is_not_guessed_from_paragraph_count(tmp_path):
    original = tmp_path / "lines.txt"
    original.write_text("\nFirst\n\n\n\nSecond\n\nThird", encoding="utf-8")
    doc = parse_document(original, "txt", str(uuid4()), str(uuid4()))
    assert [e.line_start for e in doc.elements] == [2, 6, 8]


@pytest.mark.skipif(not os.environ.get("DA_STAGE2_TEST_DATABASE_URL"), reason="Row-lock races require owned PostgreSQL")
def test_concurrent_upload_idempotency_on_postgres(documents):
    barrier = Barrier(4)
    key = str(uuid4())

    def request_upload(_index):
        barrier.wait(timeout=10)
        return upload(documents, key=key)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(request_upload, range(4)))
    assert all(response.status_code == 202 for response in results)
    assert len({response.json()["items"][0]["id"] for response in results}) == 1
    assert documents[0].get(f"/api/v1/notebooks/{documents[3]}/sources").json()["total"] == 1


@pytest.mark.skipif(not os.environ.get("DA_STAGE2_TEST_DATABASE_URL"), reason="Row-lock races require owned PostgreSQL")
def test_concurrent_upload_quota_on_postgres(documents):
    documents[1].notebook_max_sources = 1
    barrier = Barrier(2)

    def request_upload(index):
        barrier.wait(timeout=10)
        return upload(documents, f"file{index}.txt").status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(request_upload, range(2)))
    assert sorted(results) == [202, 409]


def test_repeated_worker_loss_is_terminal_after_three_attempts(documents):
    client, settings, storage, _ = documents
    item = upload(documents).json()["items"][0]
    for _ in range(3):
        assert asyncio.run(db_call(settings, lambda db: claim(db, item["job_id"]))) is not None

        async def expire(db):
            await db.execute(update(IngestionJob).where(
                IngestionJob.id == item["job_id"],
            ).values(lease_expires_at=now() - 1))
            await db.commit()
        asyncio.run(db_call(settings, expire))
        asyncio.run(tick(settings, sender=lambda _: None, storage=storage))
    current = client.get(path(documents, item)).json()
    assert current["status"] == "failed" and current["attempts"] == 3 and current["error_code"] == "worker_lost"


def test_bucket_initialization_refuses_existing_custom_policies():
    class Client:
        def head_bucket(self, **_kwargs):
            return {}

        def get_bucket_policy(self, **_kwargs):
            return {"Policy": '{"Statement":[{"Effect":"Allow","Principal":"*"}]}'}
    storage = ObjectStorage.__new__(ObjectStorage)
    storage.bucket, storage.client = "synthetic", Client()
    with pytest.raises(StorageUnavailable):
        storage.initialize()


def test_late_put_after_cleanup_is_collected_again(documents):
    client, settings, storage, _ = documents
    item = upload(documents).json()["items"][0]
    key = f"originals/{item['id']}/{item['version_id']}"
    assert client.delete(path(documents, item), headers=headers(client)).status_code == 204

    async def expire(db):
        await db.execute(update(StoredObject).where(StoredObject.state != "active").values(not_before=now() - 1))
        await db.commit()
    asyncio.run(db_call(settings, expire))
    asyncio.run(tick(settings, sender=lambda _: None, storage=storage))
    assert key not in storage.objects
    storage.objects[key] = b"Simulated late completion of an old PUT."
    asyncio.run(db_call(settings, expire))
    asyncio.run(tick(settings, sender=lambda _: None, storage=storage))
    assert key not in storage.objects
    assert client.get(path(documents, item)).status_code == 404


def test_upload_cannot_activate_an_object_already_reserved_for_cleanup(documents, monkeypatch):
    _, settings, storage, _ = documents
    original_put = storage.put

    async def expire(db):
        await db.execute(update(StoredObject).where(StoredObject.state == "staging")
                         .values(state="delete_pending", not_before=now() + 3600))
        await db.commit()

    def late_put(key, path):
        original_put(key, path)
        asyncio.run(db_call(settings, expire))
    with monkeypatch.context() as context:
        context.setattr(storage, "put", late_put)
        response = upload(documents)
        assert response.status_code == 409 and response.json()["error"]["code"] == "upload_expired"
    assert upload(documents).status_code == 202


def test_empty_markdown_fence_does_not_change_previous_element_type(tmp_path):
    original = tmp_path / "empty-fence.md"
    original.write_text("# Heading\n\n```\n\n```\n", encoding="utf-8")
    doc = parse_document(original, "md", str(uuid4()), str(uuid4()))
    assert len(doc.elements) == 1
    assert doc.elements[0].type == "heading"


def test_storage_cleanup_stops_after_first_outage_error(documents, monkeypatch):
    _, settings, storage, _ = documents
    storage.fail_put = True
    for _ in range(3):
        assert upload(documents).status_code == 503

    async def expire(db):
        await db.execute(update(StoredObject).values(not_before=now() - 1))
        await db.commit()
    asyncio.run(db_call(settings, expire))
    calls = []

    def unavailable(key):
        calls.append(key)
        raise StorageUnavailable
    monkeypatch.setattr(storage, "delete", unavailable)
    asyncio.run(tick(settings, sender=lambda _: None, storage=storage))
    assert len(calls) == 1  # Do not multiply an S3 network timeout by up to 100 objects.


def test_dispatch_stops_after_first_broker_outage_error(documents):
    _, settings, storage, _ = documents
    for _ in range(3):
        assert upload(documents).status_code == 202
    calls = []

    def unavailable(job):
        calls.append(job)
        raise ConnectionError("Synthetic broker outage")
    asyncio.run(tick(settings, sender=unavailable, storage=storage))
    assert len(calls) == 1  # Leave subsequent due jobs untouched for the next pass.


def test_disable_owner_during_artifact_put_prevents_ready_publication(documents, monkeypatch):
    client, settings, storage, _ = documents
    owner_id = client.get("/api/v1/auth/me").json()["user"]["id"]
    item = upload(documents).json()["items"][0]
    login(client, "admin")
    original_put = storage.put

    def disable_after_put(key, file):
        original_put(key, file)
        if key.startswith("artifacts/"):
            assert client.patch(f"/api/v1/admin/users/{owner_id}", json={"is_active": False},
                                headers=headers(client)).status_code == 200
    monkeypatch.setattr(storage, "put", disable_after_put)
    run(documents, item)

    async def inspect(db):
        job = await db.get(IngestionJob, item["job_id"])
        count = await db.scalar(select(func.count()).select_from(SourceChunk))
        return job.status, job.error_code, count
    assert asyncio.run(db_call(settings, inspect)) == ("failed", "owner_inactive", 0)


@pytest.mark.skipif(not os.environ.get("DA_STAGE2_TEST_DATABASE_URL"), reason="Publication races require owned PostgreSQL")
@pytest.mark.parametrize("operation", ["disable", "cancel", "delete_notebook"])
def test_publication_races_with_account_and_source_mutations(documents, tmp_path, operation):
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    client, settings, _, notebook = documents
    owner_id = client.get("/api/v1/auth/me").json()["user"]["id"]
    item = upload(documents).json()["items"][0]
    active = asyncio.run(db_call(settings, lambda db: claim(db, item["job_id"])))
    assert active
    original = tmp_path / "race.txt"
    original.write_text("Publication race provenance.", encoding="utf-8")
    doc = parse_document(original, "txt", active.source_id, active.version_id)
    if operation == "disable":
        login(client, "admin")
    barrier = Barrier(2)

    def do_publish():
        barrier.wait(timeout=10)
        return asyncio.run(db_call(settings, lambda db: publish(db, active, doc)))

    def do_mutate():
        barrier.wait(timeout=10)
        if operation == "disable":
            return client.patch(f"/api/v1/admin/users/{owner_id}", json={"is_active": False},
                                headers=headers(client)).status_code
        if operation == "cancel":
            return client.post(path(documents, item, "/cancel"), headers=headers(client)).status_code
        return client.delete(f"/api/v1/notebooks/{notebook}", headers=headers(client)).status_code
    errors = []

    def capture_failure(context):
        errors.append(str(context.original_exception)[:2000])  # Synthetic test DB only.
    event.listen(Engine, "handle_error", capture_failure)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first, second = executor.submit(do_publish), executor.submit(do_mutate)
            published, mutation = first.result(timeout=15), second.result(timeout=15)
    finally:
        event.remove(Engine, "handle_error", capture_failure)

    async def inspect(db):
        job = await db.get(IngestionJob, item["job_id"])
        source = await db.get(Source, item["id"])
        count = await db.scalar(select(func.count()).select_from(SourceChunk))
        return job.status, count, source.deleted_at
    status, chunks, deleted_at = asyncio.run(db_call(settings, inspect))
    if operation == "delete_notebook":
        assert mutation == 204 and chunks == 0 and deleted_at is not None, errors
    elif operation == "cancel":
        assert (published, mutation, status, chunks) in {
            (True, 409, "ready", 1), (False, 200, "cancelled", 0),
        }
    else:
        assert mutation == 200
        assert (published, status, chunks) in {(True, "ready", 1), (False, "failed", 0)}


def test_duplicate_delivery_cannot_skip_storage_retry_backoff(documents):
    client, settings, storage, _ = documents
    item = upload(documents).json()["items"][0]
    storage.fail_put = True
    run(documents, item)
    current = client.get(path(documents, item)).json()
    assert current["status"] == "queued" and current["attempts"] == 1
    assert asyncio.run(db_call(settings, lambda db: claim(db, item["job_id"]))) is None

    async def make_retry_due(db):
        await db.execute(update(IngestionJob).where(IngestionJob.id == item["job_id"])
                         .values(updated_at=now() - 20))
        await db.commit()
    asyncio.run(db_call(settings, make_retry_due))
    storage.fail_put = False
    run(documents, item)
    current = client.get(path(documents, item)).json()
    assert current["status"] == "ready" and current["attempts"] == 2
