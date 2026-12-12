"""Durable, resumable indexing. PostgreSQL is authoritative; Elasticsearch is never an ACL store."""

import asyncio
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import backend.db.registry  # noqa: F401
from backend.core.security import now
from backend.db.models import User, new_id
from backend.jobs.models import IngestionJob
from backend.retrieval.config import RetrievalError, index_name, space_id
from backend.retrieval.elastic import ElasticIndex
from backend.retrieval.embedding import OllamaEmbedding
from backend.retrieval.models import RetrievalJob, SearchCleanup
from backend.sources.models import Source, SourceChunk, SourceVersion
from rag.retrieval.units import Unit, split_units
from shared.common.config import Settings, get_settings
from shared.common.db import make_engine

LEASE = 120
TRANSIENT = {"search_unavailable", "search_bulk_failed", "embedding_unavailable"}


async def cleanup_marker(db: AsyncSession, job: RetrievalJob) -> None:
    marker = await db.scalar(select(SearchCleanup).where(
        SearchCleanup.index_name == job.index_name, SearchCleanup.build_id == job.build_id,
    ))
    if marker is None:
        db.add(SearchCleanup(index_name=job.index_name, space_id=job.space_id,
                             build_id=job.build_id, available_at=now() + 300))


async def lock_job(db: AsyncSession, identity: str) -> tuple[Source, RetrievalJob] | None:
    source_id = await db.scalar(select(SourceVersion.source_id).join(
        RetrievalJob, RetrievalJob.version_id == SourceVersion.id,
    ).where(RetrievalJob.id == identity))
    source = await db.scalar(select(Source).where(Source.id == source_id).with_for_update()
                             .execution_options(populate_existing=True)) if source_id else None
    job = await db.scalar(select(RetrievalJob).where(RetrievalJob.id == identity).with_for_update()
                          .execution_options(populate_existing=True))
    return (source, job) if source and job else None


async def create_job(db: AsyncSession, version_id: str, settings: Settings) -> RetrievalJob:
    job = RetrievalJob(
        id=new_id(), version_id=version_id, space_id=space_id(settings), index_name=index_name(settings),
        build_id=new_id(), status="queued", cursor=0, total_units=0, attempts=0,
        lexical_only=False, next_attempt_at=now(), updated_at=now(),
    )
    db.add(job)
    await db.flush()
    return job


async def discover(db: AsyncSession, settings: Settings) -> int:
    space = space_id(settings)
    existing = select(RetrievalJob.id).where(
        RetrievalJob.version_id == SourceVersion.id, RetrievalJob.space_id == space,
    ).exists()
    versions = (await db.scalars(select(SourceVersion.id).join(Source).join(
        IngestionJob, IngestionJob.version_id == SourceVersion.id,
    ).join(User, User.id == Source.owner_id).where(
        Source.deleted_at.is_(None), Source.notebook_id.is_not(None), User.is_active.is_(True),
        IngestionJob.status == "ready", ~existing,
    ).limit(100))).all()
    added = 0
    for version_id in versions:
        source_id = await db.scalar(select(SourceVersion.source_id).where(SourceVersion.id == version_id))
        source = await db.scalar(select(Source).where(Source.id == source_id).with_for_update()
                                 .execution_options(populate_existing=True))
        if source is None or source.deleted_at is not None or source.notebook_id is None:
            await db.rollback()
            continue
        job = await db.scalar(select(RetrievalJob).where(
            RetrievalJob.version_id == version_id, RetrievalJob.space_id == space,
        ))
        if job is None:
            await create_job(db, version_id, settings)
            added += 1
        await db.commit()
    return added


@dataclass(frozen=True)
class IndexRun:
    id: str
    token: str
    build: str
    source: str
    version: str
    owner: str
    notebook: str


def current(source: Source, job: RetrievalJob, run: IndexRun) -> bool:
    return (source.deleted_at is None and source.notebook_id == run.notebook
            and job.status == "indexing" and job.run_token == run.token and job.build_id == run.build
            and (job.lease_expires_at or 0) > now())


async def claim(db: AsyncSession, identity: str, settings: Settings) -> tuple[IndexRun, int, bool] | None:
    locked = await lock_job(db, identity)
    if locked is None:
        return None
    source, job = locked
    if (job.status != "queued" or job.space_id != space_id(settings)
            or source.deleted_at is not None or source.notebook_id is None):
        return None
    if job.error_code and now() < job.updated_at + 2 ** min(job.attempts, 3):
        return None
    if not await db.scalar(select(User.is_active).where(User.id == source.owner_id)):
        job.status, job.error_code, job.updated_at = "failed", "owner_inactive", now()
        await db.commit()
        return None
    if not await db.scalar(select(IngestionJob.id).where(
        IngestionJob.version_id == job.version_id, IngestionJob.status == "ready",
    )):
        return None
    token = new_id()
    job.status, job.run_token, job.lease_expires_at = "indexing", token, now() + LEASE
    job.attempts += 1
    job.updated_at = now()
    await db.commit()
    return (IndexRun(job.id, token, job.build_id, source.id, job.version_id, source.owner_id, source.notebook_id),
            job.cursor, job.lexical_only)


async def progress(
    db: AsyncSession, run: IndexRun, cursor: int, total: int, lexical_only: bool, *, final: bool = False,
) -> bool:
    if final:
        # FOR SHARE is intentionally compatible with source/notebook FK checks.
        owner = await db.scalar(select(User).where(User.id == run.owner).with_for_update(read=True)
                                .execution_options(populate_existing=True))
        if owner is None or not owner.is_active:
            return False
    locked = await lock_job(db, run.id)
    if locked is None or not current(*locked, run):
        return False
    _, job = locked
    job.cursor, job.total_units, job.lexical_only = cursor, total, lexical_only
    job.lease_expires_at, job.updated_at = now() + LEASE, now()
    if final:
        job.status = "degraded" if lexical_only else "ready"
        job.error_code = "embedding_unavailable" if lexical_only else None
        job.run_token, job.lease_expires_at = None, None
    await db.commit()
    return True


async def fail(db: AsyncSession, run: IndexRun, code: str) -> None:
    locked = await lock_job(db, run.id)
    if locked is None or not current(*locked, run):
        return
    _, job = locked
    job.status = "queued" if code in TRANSIENT and job.attempts < 3 else "failed"
    job.error_code, job.updated_at = code, now()
    job.run_token, job.lease_expires_at = None, None
    job.next_attempt_at = now() + 2 ** min(job.attempts, 3)
    await db.commit()


async def index_version(
    identity: str, settings: Settings | None = None, *,
    embedding: OllamaEmbedding | None = None, index: ElasticIndex | None = None,
) -> None:
    settings = settings or get_settings()
    if not settings.retrieval_enabled or not settings.database_enabled:
        return
    engine = make_engine(settings.database_url.get_secret_value())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as db:
            claimed = await claim(db, identity, settings)
        if claimed is None:
            return
        run, cursor, lexical = claimed
        try:
            embedding, index = embedding or OllamaEmbedding(settings), index or ElasticIndex(settings)
            await asyncio.to_thread(index.check)
            async with factory() as db:
                chunks = (await db.scalars(select(SourceChunk).where(
                    SourceChunk.version_id == run.version,
                ).order_by(SourceChunk.ordinal))).all()
            units = [unit for chunk in chunks for unit in split_units(chunk.id, chunk.text, settings.embedding_input_bytes)]
            if not units or len(units) > 20_000 or cursor > len(units):
                raise RetrievalError("index_content_invalid", 409)
            batch_size = settings.embedding_batch_size
            for _ in range(4):  # Yield after four batches; one large source must not monopolize the queue.
                async with factory() as db:
                    if not await progress(db, run, cursor, len(units), lexical):
                        return
                batch: list[Unit] = units[cursor:cursor + batch_size]
                if not batch:
                    async with factory() as db:
                        if not await progress(db, run, cursor, len(units), lexical, final=True):
                            await fail(db, run, "owner_inactive")
                    return
                vectors: list[list[float]] | None = None
                if not lexical:
                    try:
                        vectors = await asyncio.to_thread(embedding.embed, [unit.text for unit in batch])
                    except RetrievalError as exc:
                        if not settings.retrieval_bm25_fallback or exc.code not in {"embedding_unavailable", "embedding_model_missing"}:
                            raise
                        lexical = True
                documents: list[tuple[str, dict[str, Any]]] = []
                for offset, unit in enumerate(batch):
                    body: dict[str, Any] = {
                        "owner_id": run.owner, "notebook_id": run.notebook, "source_id": run.source,
                        "version_id": run.version, "chunk_id": unit.chunk_id, "space_id": space_id(settings),
                        "build_id": run.build, "unit_order": cursor + offset,
                        "char_start": unit.start, "char_end": unit.end, "text": unit.text,
                    }
                    if vectors is not None:
                        body["vector"] = vectors[offset]
                    documents.append((run.build + "-" + unit.id, body))
                await asyncio.to_thread(index.bulk, documents)
                cursor += len(batch)
                async with factory() as db:
                    if not await progress(db, run, cursor, len(units), lexical):
                        return
                if cursor == len(units):
                    async with factory() as db:
                        if not await progress(db, run, cursor, len(units), lexical, final=True):
                            await fail(db, run, "owner_inactive")
                    return
            # Persisted cursor/build make a retry idempotent even after process/queue loss.
            async with factory() as db:
                locked = await lock_job(db, run.id)
                if locked and current(*locked, run):
                    job = locked[1]
                    job.status, job.run_token, job.lease_expires_at = "queued", None, None
                    job.attempts, job.error_code, job.next_attempt_at, job.updated_at = 0, None, now() + 1, now()
                    await db.commit()
        except RetrievalError as exc:
            async with factory() as db:
                await fail(db, run, exc.code)
    finally:
        await engine.dispose()
