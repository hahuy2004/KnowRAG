import asyncio
import codecs
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from backend.core.dependencies import Identity
from backend.core.security import now
from backend.db.models import new_id
from backend.jobs.models import IngestionJob, JobOutbox
from backend.notebooks.service import owned_notebook
from backend.sources.models import Source, SourceChunk, SourceVersion, StoredObject, UploadBatch
from backend.sources.schemas import ChunkPage, ChunkRead, SourcePage, SourceRead, UploadRead
from backend.sources.storage import ObjectStorage
from shared.common.config import Settings

OBJECT_GRACE_SECONDS = 300  # Longer than bounded parser + storage requests + lease.


class SourceError(Exception):
    def __init__(self, code: str, status: int = 409) -> None:
        super().__init__(code)
        self.code, self.status = code, status


@dataclass
class PreparedUpload:
    filename: str
    kind: str
    size: int
    sha256: str
    path: Path
    source_id: str
    version_id: str

    @property
    def object_key(self) -> str:
        return f"originals/{self.source_id}/{self.version_id}"


async def prepare_upload(file: UploadFile, directory: Path, settings: Settings) -> PreparedUpload:
    filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    filename = re.sub(r"[\x00-\x1f\x7f]", "", filename).strip()[:255]
    kind = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if not filename or kind not in {"pdf", "txt", "md"}:
        raise SourceError("unsupported_file_type", 415)
    source_id, version_id = new_id(), new_id()
    path = directory / version_id
    checksum, size, first = hashlib.sha256(), 0, b""
    decoder = codecs.getincrementaldecoder("utf-8-sig")("strict") if kind != "pdf" else None
    try:
        with path.open("wb") as output:
            while part := await file.read(65536):
                if not first:
                    first = part[:1024]
                size += len(part)
                if size > settings.upload_file_bytes:
                    raise SourceError("file_too_large", 413)
                if decoder:
                    decoded = decoder.decode(part)
                    if any(ord(c) < 32 and c not in "\t\n\r\f" for c in decoded):
                        raise SourceError("invalid_text_file", 422)
                checksum.update(part)
                output.write(part)
            if decoder:
                decoder.decode(b"", final=True)
    except UnicodeError:
        raise SourceError("invalid_text_encoding", 422) from None
    if not size:
        raise SourceError("empty_file", 422)
    if kind == "pdf" and not first.startswith(b"%PDF-"):
        raise SourceError("invalid_pdf_signature", 422)
    if kind != "pdf" and first.startswith((b"%PDF-", b"PK\x03\x04", b"MZ", b"\x89PNG", b"\xff\xd8")):
        raise SourceError("file_type_mismatch", 422)
    return PreparedUpload(filename, kind, size, checksum.hexdigest(), path, source_id, version_id)


def source_read(source: Source, version: SourceVersion, job: IngestionJob) -> SourceRead:
    assert source.notebook_id is not None
    return SourceRead(
        id=source.id, notebook_id=source.notebook_id, title=source.title, filename=source.filename,
        kind=source.kind, version_id=version.id, version_number=version.number,
        sha256=version.sha256, size_bytes=version.size_bytes, created_at=source.created_at,
        job_id=job.id, status=job.status, stage=job.stage, progress=job.progress,
        attempts=job.attempts, error_code=job.error_code, updated_at=job.updated_at,
    )


async def owned_source(
    notebook_id: UUID, source_id: UUID, identity: Identity, db: AsyncSession, *, lock: bool = False,
) -> tuple[Source, SourceVersion, IngestionJob]:
    await owned_notebook(notebook_id, identity, db, lock=lock)
    query = select(Source).where(
        Source.id == str(source_id), Source.notebook_id == str(notebook_id),
        Source.owner_id == identity.user.id, Source.deleted_at.is_(None),
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    source = await db.scalar(query)
    if source is None:
        raise SourceError("source_not_found", 404)
    version = (await db.scalars(select(SourceVersion).where(SourceVersion.source_id == source.id))).one()
    job_query = select(IngestionJob).where(IngestionJob.version_id == version.id)
    if lock:
        job_query = job_query.with_for_update().execution_options(populate_existing=True)
    job = (await db.scalars(job_query)).one()
    return source, version, job


async def batch_replay(
    notebook_id: UUID, key: str, fingerprint: str, db: AsyncSession,
) -> UploadRead | None:
    batch = await db.scalar(select(UploadBatch).where(
        UploadBatch.notebook_id == str(notebook_id), UploadBatch.idempotency_key == key,
    ))
    if batch is None:
        return None
    if batch.fingerprint != fingerprint:
        raise SourceError("idempotency_conflict")
    rows = (await db.execute(select(Source, SourceVersion, IngestionJob)
                            .join(SourceVersion, SourceVersion.source_id == Source.id)
                            .join(IngestionJob, IngestionJob.version_id == SourceVersion.id)
                            .where(Source.upload_id == batch.id).order_by(Source.created_at, Source.id))).all()
    if any(row[0].deleted_at is not None for row in rows):
        raise SourceError("upload_already_deleted", 410)
    return UploadRead(items=[source_read(*row) for row in rows], replayed=True)


async def accept_upload(
    notebook_id: UUID, key: str, files: list[PreparedUpload], identity: Identity,
    db: AsyncSession, storage: ObjectStorage, settings: Settings,
) -> UploadRead:
    fingerprint = hashlib.sha256(json.dumps(
        [(f.filename, f.kind, f.size, f.sha256) for f in files], ensure_ascii=True,
    ).encode()).hexdigest()
    await owned_notebook(notebook_id, identity, db, lock=True)
    replay = await batch_replay(notebook_id, key, fingerprint, db)
    if replay:
        return replay
    await check_quotas(str(notebook_id), len(files), sum(f.size for f in files), db, settings)
    # A ledger reservation commits before S3 writes. Interrupted uploads are collectable.
    for file in files:
        db.add(StoredObject(key=file.object_key, state="staging", not_before=now() + OBJECT_GRACE_SECONDS))
    await db.commit()
    try:
        for file in files:
            await asyncio.to_thread(storage.put, file.object_key, file.path)
        # Serialize quota/idempotency decisions on the notebook after the bounded S3 I/O.
        await owned_notebook(notebook_id, identity, db, lock=True)
        replay = await batch_replay(notebook_id, key, fingerprint, db)
        if replay:
            await db.rollback()
            return replay
        await check_quotas(str(notebook_id), len(files), sum(f.size for f in files), db, settings)
        batch = UploadBatch(id=new_id(), notebook_id=str(notebook_id), idempotency_key=key, fingerprint=fingerprint)
        db.add(batch)
        await db.flush()
        result = []
        for file in files:
            source = Source(
                id=file.source_id, notebook_id=str(notebook_id), owner_id=identity.user.id,
                upload_id=batch.id, title=file.filename, filename=file.filename, kind=file.kind, created_at=now(),
            )
            db.add(source)
            await db.flush()
            version = SourceVersion(id=file.version_id, source_id=source.id, number=1,
                                    sha256=file.sha256, size_bytes=file.size, object_key=file.object_key)
            db.add(version)
            await db.flush()
            job = IngestionJob(id=new_id(), version_id=version.id, status="queued", stage="queued",
                               progress=0, attempts=0, updated_at=now())
            db.add(job)
            await db.flush()
            db.add(JobOutbox(job_id=job.id, available_at=now(), deliveries=0))
            obj = await db.scalar(select(StoredObject).where(StoredObject.key == file.object_key)
                                  .with_for_update().execution_options(populate_existing=True))
            if obj is None or obj.state != "staging" or obj.not_before <= now():
                raise SourceError("upload_expired")
            obj.source_id, obj.state = source.id, "active"
            result.append(source_read(source, version, job))
        await db.commit()
        return UploadRead(items=result, replayed=False)
    except BaseException:
        await db.rollback()
        raise


async def tombstone(source: Source, db: AsyncSession) -> None:
    from backend.retrieval.jobs import cleanup_marker
    from backend.retrieval.models import RetrievalJob

    source.deleted_at = now()
    versions = (await db.scalars(select(SourceVersion.id).where(SourceVersion.source_id == source.id))).all()
    jobs = (await db.scalars(select(IngestionJob).where(IngestionJob.version_id.in_(versions)).with_for_update())).all()
    for job in jobs:
        job.status, job.stage, job.run_token = "cancelled", "deleted", None
        job.lease_expires_at, job.updated_at = None, now()
    retrieval_jobs = (await db.scalars(select(RetrievalJob).where(
        RetrievalJob.version_id.in_(versions),
    ).with_for_update())).all()
    for retrieval_job in retrieval_jobs:
        await cleanup_marker(db, retrieval_job)
        retrieval_job.status, retrieval_job.run_token = "deleted", None
        retrieval_job.lease_expires_at, retrieval_job.updated_at = None, now()
    await db.execute(delete(SourceChunk).where(SourceChunk.version_id.in_(versions)))
    objects = (await db.scalars(select(StoredObject).where(StoredObject.source_id == source.id))).all()
    for obj in objects:
        obj.state, obj.not_before = "delete_pending", now() + OBJECT_GRACE_SECONDS


async def check_quotas(
    notebook_id: str, new_sources: int, new_bytes: int, db: AsyncSession, settings: Settings,
) -> None:
    total, used = (await db.execute(select(func.count(), func.coalesce(func.sum(SourceVersion.size_bytes), 0))
                                  .select_from(Source).join(SourceVersion)
                                  .where(Source.notebook_id == notebook_id, Source.deleted_at.is_(None)))).one()
    pending = await db.scalar(select(func.count()).select_from(IngestionJob)
                              .join(SourceVersion).join(Source)
                              .where(Source.notebook_id == notebook_id, Source.deleted_at.is_(None),
                                     IngestionJob.status.in_(["queued", "processing"])))
    if total + new_sources > settings.notebook_max_sources or used + new_bytes > settings.notebook_storage_bytes:
        raise SourceError("notebook_quota_exceeded")
    if (pending or 0) + (new_sources or 1) > settings.notebook_pending_jobs:
        raise SourceError("too_many_pending_jobs", 429)


async def change_job(
    source: Source, job: IngestionJob, action: str, db: AsyncSession, settings: Settings,
) -> None:
    if action == "cancel":
        if job.status not in {"queued", "processing"}:
            raise SourceError("job_not_cancellable")
        job.status, job.stage = "cancelled", "cancelled"
    else:
        if job.status not in {"failed", "cancelled"}:
            raise SourceError("job_not_retryable")
        assert source.notebook_id is not None
        await check_quotas(source.notebook_id, 0, 0, db, settings)
        job.status, job.stage, job.progress, job.attempts = "queued", "queued", 0, 0
        job.error_code = None
        outbox = await db.get(JobOutbox, job.id)
        assert outbox is not None
        outbox.available_at = now()
    if job.artifact_key:
        obj = await db.get(StoredObject, job.artifact_key)
        if obj is not None and obj.state != "active":
            obj.state, obj.not_before = "delete_pending", now() + OBJECT_GRACE_SECONDS
    job.run_token, job.lease_expires_at, job.updated_at = None, None, now()
    await db.commit()


async def list_sources(
    notebook_id: UUID, identity: Identity, db: AsyncSession, page: int, page_size: int,
) -> SourcePage:
    await owned_notebook(notebook_id, identity, db)
    query = (select(Source, SourceVersion, IngestionJob)
             .join(SourceVersion, SourceVersion.source_id == Source.id)
             .join(IngestionJob, IngestionJob.version_id == SourceVersion.id)
             .where(Source.notebook_id == str(notebook_id), Source.deleted_at.is_(None)))
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await db.execute(query.order_by(Source.created_at.desc(), Source.id)
                            .offset((page - 1) * page_size).limit(page_size))).all()
    return SourcePage(items=[source_read(*row) for row in rows], total=total or 0, page=page, page_size=page_size)


async def rename_source(
    notebook_id: UUID, source_id: UUID, title: str, identity: Identity, db: AsyncSession,
) -> SourceRead:
    source, version, job = await owned_source(notebook_id, source_id, identity, db, lock=True)
    source.title = title
    await db.commit()
    return source_read(source, version, job)


async def delete_source(notebook_id: UUID, source_id: UUID, identity: Identity, db: AsyncSession) -> None:
    source, _, _ = await owned_source(notebook_id, source_id, identity, db, lock=True)
    await tombstone(source, db)
    await db.commit()


async def operate_job(
    notebook_id: UUID, source_id: UUID, action: str, identity: Identity, db: AsyncSession, settings: Settings,
) -> SourceRead:
    source, version, job = await owned_source(notebook_id, source_id, identity, db, lock=True)
    await change_job(source, job, action, db, settings)
    return source_read(source, version, job)


async def preview_chunks(
    notebook_id: UUID, source_id: UUID, identity: Identity, db: AsyncSession, page: int, page_size: int,
) -> ChunkPage:
    _, version, job = await owned_source(notebook_id, source_id, identity, db)
    if job.status != "ready":
        raise SourceError("document_not_ready")
    query = select(SourceChunk).where(SourceChunk.version_id == version.id)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await db.scalars(query.order_by(SourceChunk.ordinal).offset((page - 1) * page_size).limit(page_size))).all()
    return ChunkPage(source_id=str(source_id), version_id=version.id,
                     items=[ChunkRead.model_validate(row) for row in rows],
                     total=total or 0, page=page, page_size=page_size)


async def read_original(version: SourceVersion, storage: ObjectStorage) -> bytes:
    content = await asyncio.to_thread(storage.read, version.object_key, version.size_bytes)
    if len(content) != version.size_bytes or hashlib.sha256(content).hexdigest() != version.sha256:
        raise SourceError("original_integrity_error", 503)
    return content
