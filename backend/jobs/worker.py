"""Lease/fencing-aware ingestion. Native parsing runs in a bounded child, not an API worker."""

import asyncio
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import backend.db.registry  # noqa: F401
from backend.core.security import now
from backend.db.models import User, new_id
from backend.jobs.models import IngestionJob, JobOutbox
from backend.sources.models import Source, SourceChunk, SourceVersion, StoredObject
from backend.sources.service import OBJECT_GRACE_SECONDS
from backend.sources.storage import ObjectStorage, StorageUnavailable
from rag.ingestion.errors import ParseFailure
from shared.common.config import Settings, get_settings
from shared.common.db import make_engine
from shared.documents import Document

LEASE_SECONDS = 120
SAFE_ERRORS = {
    "encrypted_pdf", "page_limit", "needs_ocr", "invalid_pdf", "invalid_encoding",
    "content_limit", "empty_content", "unsupported_type", "parse_failed",
}


class FencedRun(Exception):
    pass


@dataclass(frozen=True)
class Run:
    job_id: str
    source_id: str
    version_id: str
    run_token: str
    kind: str
    object_key: str
    artifact_key: str
    sha256: str
    size_bytes: int


async def lock_job(db: AsyncSession, job_id: str) -> tuple[Source, IngestionJob] | None:
    source_id = await db.scalar(select(SourceVersion.source_id).join(
        IngestionJob, IngestionJob.version_id == SourceVersion.id,
    ).where(IngestionJob.id == job_id))
    if source_id is None:
        return None
    source = await db.scalar(select(Source).where(Source.id == source_id).with_for_update()
                             .execution_options(populate_existing=True))
    job = await db.scalar(select(IngestionJob).where(IngestionJob.id == job_id).with_for_update()
                          .execution_options(populate_existing=True))
    return (source, job) if source and job else None


def valid_run(source: Source, job: IngestionJob, run: Run) -> bool:
    return (source.deleted_at is None and source.notebook_id is not None
            and job.status == "processing" and job.run_token == run.run_token
            and (job.lease_expires_at or 0) > now())


async def claim(db: AsyncSession, job_id: str) -> Run | None:
    locked = await lock_job(db, job_id)
    if not locked:
        return None
    source, job = locked
    if job.status != "queued" or source.deleted_at is not None or source.notebook_id is None:
        return None
    if (job.error_code == "storage_unavailable" and job.attempts > 0
            and now() < job.updated_at + 2 ** min(job.attempts, 3)):
        # Old broker duplicates may still exist when a transient failure requeues a job.
        # Check the retry deadline at claim, not only in the outbox dispatcher.
        return None
    active = await db.scalar(select(User.is_active).where(User.id == source.owner_id))
    if not active:
        job.status, job.stage, job.error_code = "failed", "failed", "owner_inactive"
        job.updated_at = now()
        await db.commit()
        return None
    version = await db.get(SourceVersion, job.version_id)
    assert version is not None
    run_token = new_id()
    key = f"artifacts/{version.id}/{run_token}.json"
    db.add(StoredObject(key=key, source_id=source.id, state="staging", not_before=now() + OBJECT_GRACE_SECONDS))
    job.status, job.stage, job.progress = "processing", "downloading", 10
    job.run_token, job.artifact_key = run_token, key
    job.attempts += 1
    job.lease_expires_at, job.updated_at = now() + LEASE_SECONDS, now()
    await db.commit()
    return Run(job.id, source.id, version.id, run_token, source.kind,
               version.object_key, key, version.sha256, version.size_bytes)


async def heartbeat(db: AsyncSession, run: Run, stage: str, progress: int) -> None:
    locked = await lock_job(db, run.job_id)
    if locked is None or not valid_run(*locked, run):
        raise FencedRun
    source, job = locked
    if not await db.scalar(select(User.is_active).where(User.id == source.owner_id)):
        raise ParseFailure("owner_inactive")
    job.stage, job.progress = stage, progress
    job.lease_expires_at, job.updated_at = now() + LEASE_SECONDS, now()
    obj = await db.get(StoredObject, run.artifact_key)
    if obj:
        obj.not_before = now() + OBJECT_GRACE_SECONDS
    await db.commit()


async def parse_child(
    input_path: Path, output_path: Path, run: Run, settings: Settings,
    factory: async_sessionmaker[AsyncSession],
) -> Document:
    command = [
        sys.executable, "-m", "rag.ingestion.cli", "--input", str(input_path.resolve()),
        "--output", str(output_path.resolve()), "--kind", run.kind,
        "--source-id", run.source_id, "--version-id", run.version_id,
        "--max-pages", str(settings.parser_max_pages), "--max-chars", str(settings.parser_max_text_chars),
        "--chunk-tokens", str(settings.chunk_tokens),
    ]
    child = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    started, last_beat = time.monotonic(), 0.0
    try:
        while child.poll() is None:
            if time.monotonic() - started > settings.parser_timeout_seconds:
                raise ParseFailure("parser_timeout")
            if output_path.exists() and output_path.stat().st_size > settings.artifact_max_bytes:
                raise ParseFailure("artifact_limit")
            if time.monotonic() - last_beat > 2:
                async with factory() as db:
                    await heartbeat(db, run, "parsing", 30)
                last_beat = time.monotonic()
            await asyncio.sleep(0.2)
        if child.returncode != 0 or not output_path.exists():
            raise ParseFailure("parser_crashed")
        if output_path.stat().st_size > settings.artifact_max_bytes:
            raise ParseFailure("artifact_limit")
        payload = output_path.read_bytes()
        data = json.loads(payload)
        if "error_code" in data:
            code = data["error_code"]
            raise ParseFailure(code if code in SAFE_ERRORS else "parse_failed")
        document = Document.model_validate(data)
        if document.source_id != run.source_id or document.version_id != run.version_id:
            raise ParseFailure("artifact_integrity_error")
        return document
    finally:
        if child.poll() is None:
            child.kill()
        await asyncio.to_thread(child.wait)


async def fail_run(db: AsyncSession, run: Run, code: str, *, transient: bool = False) -> None:
    locked = await lock_job(db, run.job_id)
    if not locked or locked[1].run_token != run.run_token:
        return
    source, job = locked
    job.status = "queued" if transient and job.attempts < 3 else "failed"
    if source.deleted_at is not None or source.notebook_id is None:
        job.status = "cancelled"
    job.stage, job.error_code = job.status, code
    job.run_token, job.lease_expires_at, job.updated_at = None, None, now()
    obj = await db.get(StoredObject, run.artifact_key)
    if obj:
        obj.state, obj.not_before = "delete_pending", now() + OBJECT_GRACE_SECONDS
    outbox = await db.get(JobOutbox, job.id)
    if outbox:
        outbox.available_at = now() + 2 ** job.attempts
    await db.commit()


async def publish(db: AsyncSession, run: Run, document: Document) -> bool:
    # Serialize publication with account disable. FOR SHARE prevents user updates but
    # remains compatible with FK FOR KEY SHARE checks during notebook cascade deletion.
    # A stronger FOR UPDATE here deadlocks against source locks held by that deletion.
    # Take this lock FIRST; other worker paths only read User without row locks.
    owner_id = await db.scalar(select(Source.owner_id).where(Source.id == run.source_id))
    owner = await db.scalar(select(User).where(User.id == owner_id).with_for_update(read=True)
                            .execution_options(populate_existing=True))
    locked = await lock_job(db, run.job_id)
    if not locked or not valid_run(*locked, run):
        obj = await db.get(StoredObject, run.artifact_key)
        if obj and obj.state != "active":
            obj.state, obj.not_before = "delete_pending", now() + OBJECT_GRACE_SECONDS
            await db.commit()
        return False
    if owner is None or not owner.is_active:
        await fail_run(db, run, "owner_inactive")
        return False
    _, job = locked
    db.add_all([SourceChunk(
        id=c.id, version_id=run.version_id, ordinal=c.ordinal, element_id=c.element_id,
        section=c.section, page=c.page, bbox=c.bbox, text=c.text, lexical_tokens=c.lexical_tokens,
    ) for c in document.chunks])
    job.status, job.stage, job.progress = "ready", "ready", 100
    job.run_token, job.lease_expires_at, job.error_code, job.updated_at = None, None, None, now()
    obj = await db.get(StoredObject, run.artifact_key)
    assert obj is not None
    obj.state = "active"
    await db.commit()
    return True


async def ingest(job_id: str, settings: Settings | None = None, storage: ObjectStorage | None = None) -> None:
    settings = settings or get_settings()
    if not settings.ingestion_enabled or not settings.database_enabled:
        return
    engine = make_engine(settings.database_url.get_secret_value())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    run: Run | None = None
    try:
        async with factory() as db:
            run = await claim(db, job_id)
        if run is None:
            return
        try:
            storage = storage or ObjectStorage(settings)
            root = Path(".local")
            root.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="ingestion-", dir=root) as directory:
                original, parsed = Path(directory) / "original", Path(directory) / "document.json"
                await asyncio.to_thread(storage.download, run.object_key, original, run.size_bytes)
                if original.stat().st_size != run.size_bytes or hashlib.sha256(original.read_bytes()).hexdigest() != run.sha256:
                    raise ParseFailure("checksum_mismatch")
                async with factory() as db:
                    await heartbeat(db, run, "parsing", 30)
                document = await parse_child(original, parsed, run, settings, factory)
                async with factory() as db:
                    await heartbeat(db, run, "publishing", 85)
                await asyncio.to_thread(storage.put, run.artifact_key, parsed)
                async with factory() as db:
                    await publish(db, run, document)
        except FencedRun:
            pass
        except StorageUnavailable:
            async with factory() as db:
                await fail_run(db, run, "storage_unavailable", transient=True)
        except ParseFailure as exc:
            async with factory() as db:
                await fail_run(db, run, exc.code)
        except (ValueError, OSError):
            async with factory() as db:
                await fail_run(db, run, "parse_failed")
    finally:
        await engine.dispose()
